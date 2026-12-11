"""Admin endpoints for advisory executions and approval records."""

from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.agentic_ai import config
from inventra_ai.agentic_ai.agents.catalog import SPECIALISTS
from inventra_ai.agentic_ai.contracts.types import RunRequest
from inventra_ai.agentic_ai.planning.supervisor import ROUTES
from inventra_ai.agentic_ai.services import runs
from inventra_ai.agentic_ai.state import tables as t
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.api.v1.genai import Actor
from inventra_ai.api.v1.ml import Page, Size, item, listing
from inventra_ai.db.session import DatabaseUnavailable, db_session
from inventra_ai.genai.contracts.types import Payload
from inventra_ai.ml.config import Source

router = APIRouter(prefix="/agents", tags=["agents"], route_class=CatalogRoute)
R = t.runs.c


class Decision(Payload):
    version: int = Field(ge=1)
    checksum: str = Field(pattern=r"^[0-9a-f]{64}$")


def factory(request):
    value = request.app.state.db_session_factory
    if value is None:
        raise DatabaseUnavailable("Database not configured")
    return value


def public_run(row):
    return {
        key: value
        for key, value in dict(row).items()
        if key not in {"request_hash", "request_key", "request_payload"}
    }


def execute_run(request, actor, source, run_id):
    store = factory(request)
    try:
        return public_run(
            runs.run_graph(
                store,
                store.kw["bind"],
                actor,
                source,
                run_id,
                config.settings(),
                request.app.state.settings.business_timezone,
            )
        )
    except ImportError:
        raise HTTPException(503, detail="Agent dependencies unavailable") from None
    except (SQLAlchemyError, psycopg.Error):
        raise DatabaseUnavailable("Agent storage unavailable") from None


@router.get("")
def agents(actor: Actor, source_type: Source) -> dict:
    settings = config.settings()
    return {
        "source_type": source_type,
        "supervisor": {"mode": settings.mode},
        "specialists": {
            name: {
                "description": spec.description,
                "tools": spec.tools,
                "enabled": name in settings.enabled_agents,
            }
            for name, spec in SPECIALISTS.items()
        },
    }


@router.get("/tools")
def tools(actor: Actor, source_type: Source) -> list[dict]:
    try:
        from inventra_ai.agentic_ai.tools.registry import manifest
    except ImportError:
        raise HTTPException(503, detail="Agent dependencies unavailable") from None
    return [
        tool
        for tool in manifest(config.settings())
        if source_type in tool["source_scopes"]
    ]


@router.get("/workflows")
def workflows(actor: Actor, source_type: Source) -> dict:
    return {"source_type": source_type, "workflows": ROUTES}


@router.post("/runs")
def create_run(
    request: Request,
    actor: Actor,
    payload: RunRequest,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=100)],
) -> dict:
    settings = config.settings()
    try:
        run, fresh = runs.reserve(factory(request), actor.id, payload, key, settings)
    except SQLAlchemyError:
        raise DatabaseUnavailable("Agent storage unavailable") from None
    if fresh or run["status"] in {"PENDING", "RUNNING"}:
        return execute_run(request, actor.id, payload.source_type, run["id"])
    return public_run(run)


def scope(actor, source_type):
    return (R.owner_id == actor.id, R.source_type == source_type)


@router.get("/runs")
def list_runs(
    request: Request,
    actor: Actor,
    source_type: Source,
    page: Page = 1,
    page_size: Size = 30,
) -> dict:
    with db_session(request) as session:
        return listing(
            session,
            select(t.runs).where(*scope(actor, source_type)),
            t.runs,
            page,
            page_size,
            public_run,
        )


@router.get("/runs/{run_id}")
def get_run(request: Request, actor: Actor, source_type: Source, run_id: UUID) -> dict:
    with db_session(request) as session:
        return public_run(runs.owned_run(session, actor.id, source_type, run_id))


@router.post("/runs/{run_id}/resume")
def resume(request: Request, actor: Actor, source_type: Source, run_id: UUID) -> dict:
    return execute_run(request, actor.id, source_type, run_id)


@router.post("/runs/{run_id}/cancel")
def cancel(request: Request, actor: Actor, source_type: Source, run_id: UUID) -> dict:
    try:
        return public_run(runs.cancel(factory(request), actor.id, source_type, run_id))
    except SQLAlchemyError:
        raise DatabaseUnavailable("Agent storage unavailable") from None


def run_collection(table):
    def endpoint(
        request: Request,
        actor: Actor,
        source_type: Source,
        run_id: UUID,
        page: Page = 1,
        page_size: Size = 30,
    ) -> dict:
        with db_session(request) as session:
            runs.owned_run(session, actor.id, source_type, run_id)
            return listing(
                session,
                select(table).where(table.c.run_id == run_id),
                table,
                page,
                page_size,
            )

    return endpoint


for path, table in (
    ("tasks", t.tasks),
    ("events", t.events),
    ("tool-calls", t.tool_calls),
):
    router.add_api_route(
        f"/runs/{{run_id}}/{path}",
        run_collection(table),
        methods=["GET"],
        name=f"agent_run_{path}",
    )


def owned_collection(table, actor, source):
    query = select(table)
    if table is t.recommendations:
        return query.join(t.runs, table.c.run_id == R.id).where(*scope(actor, source))
    return query.where(table.c.owner_id == actor.id, table.c.source_type == source)


def collections(table):
    def collection(
        request: Request,
        actor: Actor,
        source_type: Source,
        page: Page = 1,
        page_size: Size = 30,
    ) -> dict:
        with db_session(request) as session:
            return listing(
                session,
                owned_collection(table, actor, source_type),
                table,
                page,
                page_size,
            )

    def detail(
        request: Request,
        actor: Actor,
        source_type: Source,
        record_id: UUID,
    ) -> dict:
        with db_session(request) as session:
            return item(
                session,
                owned_collection(table, actor, source_type).where(
                    table.c.id == record_id
                ),
            )

    return collection, detail


for path, table in (
    ("recommendations", t.recommendations),
    ("approvals", t.approvals),
    ("evaluations", t.evaluations),
):
    collection, detail = collections(table)
    router.add_api_route(f"/{path}", collection, methods=["GET"], name=path)
    router.add_api_route(
        f"/{path}/{{record_id}}",
        detail,
        methods=["GET"],
        name=f"{path}_detail",
    )


def decision_endpoint(decision):
    def endpoint(
        request: Request,
        actor: Actor,
        source_type: Source,
        approval_id: UUID,
        payload: Decision,
    ) -> dict:
        try:
            return runs.decide(
                factory(request),
                actor.id,
                source_type,
                approval_id,
                decision,
                payload.version,
                payload.checksum,
                request.app.state.settings.business_timezone,
            )
        except SQLAlchemyError:
            raise DatabaseUnavailable("Agent storage unavailable") from None

    return endpoint


for action, decision in (
    ("approve", "approved"),
    ("reject", "rejected"),
    ("request-revision", "revision_requested"),
):
    router.add_api_route(
        f"/approvals/{{approval_id}}/{action}",
        decision_endpoint(decision),
        methods=["POST"],
        name=f"agent_approval_{action}",
    )


@router.get("/monitoring/summary")
def monitoring(request: Request, actor: Actor, source_type: Source) -> dict:
    with db_session(request) as session:
        statuses = dict(
            session.execute(
                select(R.status, func.count())
                .where(
                    *scope(actor, source_type),
                )
                .group_by(R.status)
            )
            .tuples()
            .all()
        )
        elapsed, total_steps = session.execute(
            select(
                func.avg(R.duration_ms),
                func.coalesce(func.sum(R.result["graph_steps"].as_integer()), 0),
            ).where(*scope(actor, source_type))
        ).one()
        mode_counts = dict(
            session.execute(
                select(R.mode, func.count())
                .where(*scope(actor, source_type))
                .group_by(R.mode)
            )
            .tuples()
            .all()
        )
        calls = t.tool_calls.c
        count, failures, retries = session.execute(
            select(
                func.count(),
                func.count().filter(calls.status == "error"),
                func.coalesce(func.sum(calls.retries), 0),
            )
            .select_from(t.tool_calls.join(t.runs, calls.run_id == R.id))
            .where(*scope(actor, source_type))
        ).one()
        approval = t.approvals.c
        decisions = dict(
            session.execute(
                select(approval.status, func.count())
                .where(
                    approval.owner_id == actor.id,
                    approval.source_type == source_type,
                )
                .group_by(approval.status)
            )
            .tuples()
            .all()
        )
        return {
            "runs": statuses,
            "average_execution_ms": float(elapsed) if elapsed is not None else None,
            "graph_steps": total_steps,
            "execution_modes": mode_counts,
            "tool_calls": count,
            "tool_failures": failures,
            "retries": retries,
            "approvals": decisions,
        }
