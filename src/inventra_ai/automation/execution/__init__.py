"""Synchronous execution with durable run records and PostgreSQL locks."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from logging import getLogger
from uuid import uuid4

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.exc import DBAPIError

from inventra_ai.agentic_ai.services.runs import checkpointer
from inventra_ai.automation import tables as t
from inventra_ai.automation.workflows import WORKFLOWS, RunInput
from inventra_ai.automation.workflows.business import execute

logger = getLogger(__name__)


class Conflict(ValueError):
    pass


def _lock_id(value):
    return int.from_bytes(sha256(value.encode()).digest()[:8], "big", signed=True)


def _event(session, run_id, kind, **details):
    from inventra_ai.telemetry import correlation, record

    if correlation.get():
        record("workflow", workflow_run=str(run_id), state=kind)
    session.execute(
        insert(t.events).values(id=uuid4(), run_id=run_id, kind=kind, details=details)
    )


def enabled(session, settings, workflow):
    return settings.enabled and bool(
        session.scalar(
            select(t.definitions.c.enabled).where(
                t.definitions.c.workflow == workflow.identifier
            )
        )
    )


def run(factory, settings, workflow, payload, actor, key, trigger, event_key=None):
    namespace = "webhook" if event_key else "workflow"
    key = sha256(f"{namespace}:{key}".encode()).hexdigest()
    logical_input = payload.model_dump_json(exclude={"execution_id"})
    fingerprint = sha256(logical_input.encode()).hexdigest()
    c = t.runs.c
    with factory.begin() as session:
        session.execute(
            select(
                func.pg_advisory_xact_lock(
                    _lock_id(
                        f"request:{workflow.identifier}:{payload.source}:{actor}:{key}"
                    )
                )
            )
        )
        if event_key is not None:
            session.execute(
                select(func.pg_advisory_xact_lock(_lock_id(f"webhook:{event_key}")))
            )
            if session.scalar(
                select(t.webhooks.c.id).where(t.webhooks.c.event_key == event_key)
            ):
                raise Conflict("Webhook event already processed")
        existing = (
            session.execute(
                select(t.runs).where(
                    c.workflow == workflow.identifier,
                    c.source == payload.source,
                    c.actor == actor,
                    c.request_key == key,
                )
            )
            .mappings()
            .first()
        )
        if existing:
            if existing["fingerprint"] != fingerprint:
                raise Conflict("Idempotency key already used")
            return public(existing)
        run_id = uuid4()
        start = enabled(session, settings, workflow)
        session.execute(
            insert(t.runs).values(
                id=run_id,
                workflow=workflow.identifier,
                version=workflow.version,
                source=payload.source,
                actor=actor,
                request_key=key,
                request_payload=payload.model_dump(mode="json"),
                fingerprint=fingerprint,
                execution_id=payload.execution_id,
                trigger=trigger,
                status="PENDING" if start else "SKIPPED",
                result={} if start else {"reason": "workflow_disabled"},
                finished_at=None if start else datetime.now(UTC),
            )
        )
        if event_key is not None:
            session.execute(
                insert(t.webhooks).values(
                    id=uuid4(),
                    run_id=run_id,
                    event_key=event_key,
                    actor=actor,
                    fingerprint=fingerprint,
                )
            )
        _event(session, run_id, "PENDING" if start else "SKIPPED")
    if start:
        _execute(factory, settings, workflow, payload, run_id)
    with factory() as session:
        return public(
            session.execute(select(t.runs).where(c.id == run_id)).mappings().one()
        )


def public(row):
    return {
        key: value
        for key, value in row.items()
        if key not in {"request_key", "fingerprint", "request_payload"}
    }


def _execute(factory, settings, workflow, payload, run_id):
    graph_setup_failed = False
    needs_graph = (
        (
            workflow.identifier == "WF-003"
            and payload.product_id
            and payload.warehouse_id
        )
        or (workflow.identifier == "WF-005" and settings.anomaly_agent_review)
        or (workflow.identifier == "WF-008" and settings.executive_agent_review)
    )
    if needs_graph:
        # The first checkpoint setup creates concurrent indexes. It must run
        # before taking the execution transaction's PostgreSQL snapshot.
        try:
            with checkpointer(factory.kw["bind"]):
                pass
        except Exception as error:
            graph_setup_failed = True
            logger.warning(
                "Automation checkpoint setup failed (%s)", type(error).__name__
            )
    c = t.runs.c
    with factory.begin() as session:
        claimed = session.scalar(
            select(c.id)
            .where(c.id == run_id, c.status == "PENDING")
            .with_for_update(skip_locked=True)
        )
        if claimed is None:
            return
        workflow_lock = session.scalar(
            select(
                func.pg_try_advisory_xact_lock(
                    _lock_id(f"workflow:{workflow.identifier}:{payload.source}")
                )
            )
        )
        slots = (
            session.scalar(
                select(func.pg_try_advisory_xact_lock(_lock_id(f"slot:{i}")))
            )
            for i in range(settings.max_concurrent_runs)
        )
        now = datetime.now(UTC)
        if not workflow_lock or not any(slots):
            session.execute(
                update(t.runs)
                .where(c.id == run_id)
                .values(
                    status="SKIPPED", finished_at=now, result={"reason": "capacity"}
                )
            )
            _event(session, run_id, "SKIPPED", reason="capacity")
            return
        session.execute(update(t.runs).where(c.id == run_id).values(started_at=now))
        _event(session, run_id, "RUNNING")
        try:
            with session.begin_nested():
                session.execute(
                    text("SELECT set_config('statement_timeout', :timeout, true)"),
                    {"timeout": str(settings.timeout_seconds * 1000)},
                )
                if graph_setup_failed:
                    status, result = "FAILED", {"reason": "checkpoint_setup"}
                else:
                    status, result = execute(
                        session, settings, workflow, payload, run_id, factory
                    )
        except DBAPIError as error:
            state = getattr(error.orig, "sqlstate", None)
            category = (
                "transient_database"
                if state in {"40001", "40P01", "57014"}
                else "database"
            )
            status, result = "FAILED", {"reason": category}
        except Exception as error:
            logger.warning(
                "Automation run %s failed (%s)", run_id, type(error).__name__
            )
            status, result = "FAILED", {"reason": "internal"}
        session.execute(
            update(t.runs)
            .where(c.id == run_id)
            .values(
                status=status,
                result=result,
                finished_at=datetime.now(UTC),
                error_category=result.get("reason") if status == "FAILED" else None,
            )
        )
        _event(session, run_id, status)


def retry(factory, settings, run_id, actor):
    c = t.runs.c
    with factory.begin() as session:
        row = (
            session.execute(
                select(t.runs).where(c.id == run_id, c.actor == actor).with_for_update()
            )
            .mappings()
            .first()
        )
        if row is None:
            raise Conflict("Run is unavailable")
        workflow = WORKFLOWS[row["workflow"]]
        if not enabled(session, settings, workflow):
            raise Conflict("Workflow disabled")
        if row["workflow"] in {"WF-003", "WF-006"}:
            raise Conflict("Inspect upstream state before rerunning this workflow")
        now = datetime.now(UTC)
        stale = row["status"] == "PENDING" and (
            row["created_at"] + timedelta(seconds=2 * settings.timeout_seconds) < now
        )
        transient = (
            row["status"] == "FAILED" and row["error_category"] == "transient_database"
        )
        if not stale and not transient:
            raise Conflict("Run is not eligible for retry")
        attempts = row["retry_count"]
        if attempts >= settings.max_retry_attempts:
            raise Conflict("Retry limit reached")
        delay = timedelta(seconds=settings.backoff_seconds * 2**attempts)
        if transient and now < row["finished_at"] + delay:
            raise Conflict("Retry backoff has not elapsed")
        payload = RunInput.model_validate(row["request_payload"])
        session.execute(
            update(t.runs)
            .where(c.id == run_id)
            .values(
                status="PENDING",
                finished_at=None,
                retry_count=attempts + 1,
            )
        )
        _event(session, run_id, "RECOVERY" if stale else "RETRY", attempt=attempts + 1)
    _execute(factory, settings, workflow, payload, run_id)
    with factory() as session:
        return public(
            session.execute(select(t.runs).where(c.id == run_id)).mappings().one()
        )
