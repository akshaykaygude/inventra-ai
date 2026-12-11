"""Server-owned checkpoint threads and transactional run records."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from inventra_ai.agentic_ai.contracts.types import RunRequest
from inventra_ai.agentic_ai.memory import context as memory
from inventra_ai.agentic_ai.recommendations.integrity import fingerprint as checksum
from inventra_ai.agentic_ai.state import tables as t
from inventra_ai.analytics.services.reporting import wire
from inventra_ai.genai.assistant.business import resolve_filters
from inventra_ai.genai.contracts.types import Unavailable
from inventra_ai.genai.conversations import history
from inventra_ai.models import Admin
from inventra_ai.services.catalog import (
    CatalogConflict,
    CatalogNotFound,
    CatalogValidationError,
)

R, A, REC = t.runs.c, t.approvals.c, t.recommendations.c


def owned_run(session, actor_id, source, run_id, *, lock=False):
    query = select(t.runs).where(
        R.id == run_id,
        R.owner_id == actor_id,
        R.source_type == source,
    )
    row = session.execute(query.with_for_update() if lock else query).mappings().first()
    if row is None:
        raise CatalogNotFound("Agent run not found")
    return dict(row)


def event(session, run_id, kind, **details):
    session.execute(
        insert(t.events).values(
            id=uuid4(),
            run_id=run_id,
            kind=kind,
            details=details,
        )
    )


@contextmanager
def checkpointer(engine):
    from langgraph.checkpoint.postgres import PostgresSaver
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
    from psycopg.rows import dict_row

    dsn = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(
        dsn,
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
        connect_timeout=5,
        options="-c search_path=agentic_checkpoint -c statement_timeout=15000",
    ) as connection:
        saver = PostgresSaver(
            connection,
            serde=JsonPlusSerializer(
                pickle_fallback=False, allowed_msgpack_modules=None
            ),
        )
        # Setup is serialized because LangGraph owns its checkpoint migrations.
        connection.execute("SELECT pg_advisory_lock(202612110012)")
        try:
            saver.setup()
        finally:
            connection.execute("SELECT pg_advisory_unlock(202612110012)")
        yield saver


def reserve(factory, actor, request, key, config):
    try:
        request = resolve_filters(request)
    except Unavailable as exc:
        raise CatalogValidationError(str(exc)) from None
    now = datetime.now(UTC)
    digest = checksum(request.model_dump(mode="json"))
    with factory.begin() as session:
        account = session.scalar(
            select(Admin).where(Admin.id == actor).with_for_update()
        )
        if account is None or not account.is_active:
            raise CatalogNotFound("Active Admin not found")
        scope = (R.owner_id == actor, R.source_type == request.source_type)
        existing = (
            session.execute(select(t.runs).where(*scope, R.request_key == key))
            .mappings()
            .first()
        )
        if existing:
            if existing["request_hash"] != digest:
                raise CatalogConflict("Idempotency key already used")
            return dict(existing), False
        count = session.scalar(
            select(func.count())
            .select_from(t.runs)
            .where(
                R.owner_id == actor,
                R.created_at > now - timedelta(minutes=1),
            )
        )
        if count >= config.requests_per_minute:
            raise CatalogConflict("Agent request budget exhausted")
        if request.conversation_id:
            conversation = history.owned(
                session,
                actor,
                request.source_type,
                request.conversation_id,
            )
            if conversation["archived_at"]:
                raise CatalogConflict("Conversation is archived")
        row = (
            session.execute(
                insert(t.runs)
                .values(
                    id=uuid4(),
                    owner_id=actor,
                    source_type=request.source_type,
                    conversation_id=request.conversation_id,
                    workflow=request.workflow,
                    graph_version="1",
                    mode=config.mode,
                    status="PENDING",
                    request_key=key,
                    request_hash=digest,
                    updated_at=now,
                    request_payload=request.model_dump(mode="json"),
                )
                .returning(t.runs)
            )
            .mappings()
            .one()
        )
        event(session, row["id"], "created")
        return dict(row), True


def store_graph(session, run, state, config, started):
    run_id = run["id"]
    now = datetime.now(UTC)
    for task in state.get("tasks", []):
        results = state.get("results", {}).get(task["id"])
        status = (
            "pending"
            if results is None
            else (
                "partial" if any(result["error"] for result in results) else "complete"
            )
        )
        insert_task = pg_insert(t.tasks).values(
            id=uuid4(),
            run_id=run_id,
            task_key=task["id"],
            agent=task["agent"],
            status=status,
            dependencies=task["dependencies"],
            plan=task,
            updated_at=now,
        )
        task_id = session.scalar(
            insert_task.on_conflict_do_update(
                index_elements=["run_id", "task_key"],
                set_={"status": status, "updated_at": now},
            ).returning(t.tasks.c.id)
        )
        for pos, result in enumerate(results or []):
            session.execute(
                pg_insert(t.tool_calls)
                .values(
                    id=uuid4(),
                    run_id=run_id,
                    task_id=task_id,
                    ordinal=pos,
                    tool=result["tool"],
                    status="error" if result["error"] else "success",
                    input_metadata={},
                    output_metadata={
                        "evidence_ids": [ref["id"] for ref in result["evidence"]],
                    },
                    duration_ms=result["duration_ms"],
                    retries=max(0, result["attempt_count"] - 1),
                    error_category=result["error"],
                )
                .on_conflict_do_nothing(index_elements=["task_id", "ordinal"])
            )
    state = dict(state)
    state.pop("__interrupt__", None)
    status = state.get("status", "WAITING_FOR_APPROVAL")
    if status == "WAITING_FOR_APPROVAL":
        expires = now + timedelta(hours=config.approval_hours)
        for content in state["recommendations"]:
            digest = checksum(content)
            recommendation_id = session.scalar(
                pg_insert(t.recommendations)
                .values(
                    id=uuid4(),
                    run_id=run_id,
                    requirement_key=content["type"],
                    version=1,
                    checksum=digest,
                    content=content,
                    status="pending",
                    expires_at=expires,
                    updated_at=now,
                )
                .on_conflict_do_nothing(
                    index_elements=["run_id", "requirement_key", "version"]
                )
                .returning(REC.id)
            )
            if recommendation_id:
                session.execute(
                    insert(t.approvals).values(
                        id=uuid4(),
                        run_id=run_id,
                        recommendation_id=recommendation_id,
                        owner_id=run["owner_id"],
                        source_type=run["source_type"],
                        version=1,
                        checksum=digest,
                        status="pending",
                        expires_at=expires,
                        updated_at=now,
                    )
                )
    event(session, run_id, status.lower())
    return dict(
        session.execute(
            update(t.runs)
            .where(R.id == run_id)
            .values(
                status=status,
                result=state,
                updated_at=now,
                duration_ms=(run["duration_ms"] or 0)
                + int((monotonic() - started) * 1000),
                request_payload=run["request_payload"]
                if status == "WAITING_FOR_APPROVAL"
                else None,
            )
            .returning(t.runs)
        )
        .mappings()
        .one()
    )


def run_graph(factory, engine, actor, source, run_id, config, timezone):
    from langgraph.errors import GraphRecursionError
    from langgraph.types import Command
    from langsmith import tracing_context

    from inventra_ai.agentic_ai.graphs.review import GRAPH_VERSION, Context, build
    from inventra_ai.agentic_ai.tools.registry import ToolContext

    started = monotonic()
    with factory() as session:
        preflight = owned_run(session, actor, source, run_id)
        if preflight["status"] not in {"PENDING", "RUNNING", "WAITING_FOR_APPROVAL"}:
            return preflight
    with checkpointer(engine) as saver, factory.begin() as session:
        run = owned_run(session, actor, source, run_id, lock=True)
        if run["status"] not in {"PENDING", "RUNNING", "WAITING_FOR_APPROVAL"}:
            return run
        if run["mode"] != config.mode or run["graph_version"] != GRAPH_VERSION:
            raise CatalogConflict("Execution mode or graph version unavailable")
        if not session.scalar(select(Admin.is_active).where(Admin.id == actor)):
            raise CatalogNotFound("Active Admin not found")
        request = RunRequest.model_validate(run["request_payload"])
        graph_config = {
            "configurable": {"thread_id": str(run_id)},
            "recursion_limit": config.graph_steps,
        }
        context = Context(
            ToolContext(
                factory,
                actor,
                request,
                config,
                timezone,
                started + config.duration_seconds,
            )
        )
        graph = build(saver)
        snapshot = graph.get_state(graph_config)
        if snapshot.interrupts:
            revalidate_approvals(session, run, actor, context.tools)
            decisions = session.scalars(
                select(A.status).where(A.run_id == run_id)
            ).all()
            if decisions and "pending" in decisions:
                return run
            if decisions:
                decision = next(
                    value
                    for value in (
                        "expired",
                        "rejected",
                        "revision_requested",
                        "approved",
                    )
                    if value in decisions
                )
                arg = Command(resume=decision)
            else:
                return store_graph(session, run, snapshot.values, config, started)
        elif snapshot.values and not snapshot.next:
            return store_graph(session, run, snapshot.values, config, started)
        elif snapshot.values:
            arg = None
        else:
            arg = {
                "run_id": str(run_id),
                "owner_id": str(actor),
                "source_type": source,
                "memory": memory.summary(session, run, config.conversation_history),
            }
        try:
            with tracing_context(enabled=False):
                state = graph.invoke(
                    arg, graph_config, context=context, durability="sync"
                )
        except GraphRecursionError:
            state = dict(graph.get_state(graph_config).values)
            state["status"] = "PARTIAL" if state.get("results") else "FAILED"
            state["errors"] = [*state.get("errors", []), "graph_budget"]
        return store_graph(session, run, state, config, started)


def approval_row(session, actor, source, approval_id):
    row = (
        session.execute(
            select(t.approvals).where(
                A.id == approval_id,
                A.owner_id == actor,
                A.source_type == source,
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise CatalogNotFound("Approval not found")
    return dict(row)


def save_decision(session, approval, actor, decision, now):
    approval_id = approval["id"]
    digest = approval["checksum"]
    session.execute(
        update(t.recommendations)
        .where(REC.id == approval["recommendation_id"])
        .values(status=decision, updated_at=now)
    )
    session.execute(
        insert(t.approval_events).values(
            id=uuid4(),
            approval_id=approval_id,
            actor_id=actor,
            decision=decision,
            checksum=digest,
        )
    )
    return dict(
        session.execute(
            update(t.approvals)
            .where(A.id == approval_id)
            .values(status=decision, updated_at=now)
            .returning(t.approvals)
        )
        .mappings()
        .one()
    )


def stale(approval, rec, now, timezone):
    as_of = rec["content"].get("as_of")
    today = now.astimezone(ZoneInfo(timezone)).date().isoformat()
    return now >= approval["expires_at"] or (as_of is not None and as_of != today)


def revalidate_approvals(session, run, actor, context):
    from inventra_ai.agentic_ai.tools.registry import BoundedSessions, operational_data

    now = datetime.now(UTC)
    candidates = (
        session.execute(
            select(t.approvals, REC.content)
            .join(
                t.recommendations,
                A.recommendation_id == REC.id,
            )
            .where(A.run_id == run["id"], A.status.in_(("pending", "approved")))
        )
        .mappings()
        .all()
    )
    for row in candidates:
        invalid = stale(row, row, now, context.timezone)
        expected = row["content"].get("freshness", {})
        if not invalid and row["status"] == "approved" and expected:
            business_date = now.astimezone(ZoneInfo(context.timezone)).date()
            deadline = min(
                context.deadline, monotonic() + context.config.tool_timeout_seconds
            )
            try:
                with BoundedSessions(context.factory, deadline)() as evidence_session:
                    evidence_session.execute(
                        text(
                            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                        )
                    )
                    invalid = any(
                        checksum(
                            wire(
                                operational_data(
                                    evidence_session,
                                    context,
                                    tool,
                                    business_date,
                                )
                            )
                        )
                        != digest
                        for tool, digest in expected.items()
                    )
            except Unavailable:
                invalid = True
        if invalid:
            save_decision(session, row, actor, "expired", now)


def decide(factory, actor, source, approval_id, decision, version, digest, timezone):
    with factory.begin() as session:
        approval = approval_row(session, actor, source, approval_id)
        run = owned_run(session, actor, source, approval["run_id"], lock=True)
        approval = approval_row(session, actor, source, approval_id)
        if version != approval["version"] or digest != approval["checksum"]:
            raise CatalogConflict("Recommendation version or checksum changed")
        if approval["status"] == decision:
            return approval
        if approval["status"] != "pending" or run["status"] != "WAITING_FOR_APPROVAL":
            raise CatalogConflict("Approval is no longer pending")
        rec = (
            session.execute(
                select(t.recommendations).where(
                    REC.id == approval["recommendation_id"],
                    REC.run_id == run["id"],
                )
            )
            .mappings()
            .one()
        )
        if version != rec["version"] or digest != checksum(rec["content"]):
            raise CatalogConflict("Recommendation version or checksum changed")
        now = datetime.now(UTC)
        if stale(approval, rec, now, timezone):
            decision = "expired"
        return save_decision(session, approval, actor, decision, now)


def cancel(factory, actor, source, run_id):
    with factory.begin() as session:
        run = owned_run(session, actor, source, run_id, lock=True)
        if run["status"] not in {"PENDING", "RUNNING", "WAITING_FOR_APPROVAL"}:
            return run
        now = datetime.now(UTC)
        pending = session.execute(
            update(t.approvals)
            .where(
                A.run_id == run_id,
                A.status == "pending",
            )
            .values(status="cancelled", updated_at=now)
            .returning(t.approvals)
        ).mappings()
        for approval in pending:
            session.execute(
                insert(t.approval_events).values(
                    id=uuid4(),
                    approval_id=approval["id"],
                    actor_id=actor,
                    decision="cancelled",
                    checksum=approval["checksum"],
                )
            )
        session.execute(
            update(t.recommendations)
            .where(
                REC.run_id == run_id,
                REC.status == "pending",
            )
            .values(status="cancelled", updated_at=now)
        )
        event(session, run_id, "cancelled")
        return dict(
            session.execute(
                update(t.runs)
                .where(R.id == run_id)
                .values(
                    status="CANCELLED",
                    request_payload=None,
                    updated_at=now,
                )
                .returning(t.runs)
            )
            .mappings()
            .one()
        )


def prune_checkpoints(factory, engine, actor, source, config):
    """Remove bounded batches of expired terminal checkpoint threads."""
    cutoff = datetime.now(UTC) - timedelta(days=config.checkpoint_days)
    with checkpointer(engine) as saver, factory.begin() as session:
        candidates = session.scalars(
            select(R.id)
            .where(
                R.owner_id == actor,
                R.source_type == source,
                R.updated_at < cutoff,
                R.checkpoint_pruned.is_(False),
                R.status.not_in(("PENDING", "RUNNING", "WAITING_FOR_APPROVAL")),
            )
            .order_by(R.updated_at, R.id)
            .limit(200)
            .with_for_update(skip_locked=True)
        ).all()
        for identifier in candidates:
            saver.delete_thread(str(identifier))
            event(session, identifier, "checkpoint_pruned")
            session.execute(
                update(t.runs).where(R.id == identifier).values(checkpoint_pruned=True)
            )
    return len(candidates)
