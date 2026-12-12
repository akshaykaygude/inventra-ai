"""Admin and scoped service endpoints for the automation registry."""

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from starlette.concurrency import run_in_threadpool

from inventra_ai.agentic_ai.state import tables as agent_tables
from inventra_ai.api.v1.agents import factory
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.api.v1.genai import Actor
from inventra_ai.automation import execution
from inventra_ai.automation import tables as t
from inventra_ai.automation.auth import authenticate
from inventra_ai.automation.config import AutomationSettings
from inventra_ai.automation.reports import render
from inventra_ai.automation.scheduling import cron_expression
from inventra_ai.automation.webhooks import verify
from inventra_ai.automation.workflows import WORKFLOWS, RunInput, RunOutput
from inventra_ai.data_engineering.contracts.analytics import pipeline_runs

router = APIRouter(prefix="/automation", tags=["automation"], route_class=CatalogRoute)
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]
Authorization = Annotated[str, Header(max_length=1024)]


Source = Literal["operational", "synthetic"]
Limit = Annotated[int, Query(ge=1, le=100)]


class WorkflowUpdate(BaseModel):
    enabled: bool
    schedule: str | None = Field(
        default=None,
        max_length=80,
        pattern=r"^[0-9*,/-]+ [0-9*,/-]+ [0-9*,/-]+ [0-9*,/-]+ [0-9*,/-]+$",
    )

    @field_validator("schedule")
    @classmethod
    def validate_schedule(cls, value):
        return cron_expression(value) if value is not None else None


class PreferenceUpdate(BaseModel):
    enabled: bool


def get_workflow(workflow_id):
    if workflow_id not in WORKFLOWS:
        raise HTTPException(404, "Workflow not found")
    return WORKFLOWS[workflow_id]


def describe(session, settings, workflow):
    override = session.scalar(
        select(t.definitions.c.schedule).where(
            t.definitions.c.workflow == workflow.identifier
        )
    )
    return {
        **asdict(workflow),
        "schedule": override or workflow.schedule,
        "permission": workflow.permission,
        "timezone": settings.business_timezone,
        "execution_budget_seconds": settings.timeout_seconds,
        "enabled": execution.enabled(session, settings, workflow),
        "input_schema": RunInput.model_json_schema(),
        "output_schema": RunOutput.model_json_schema(),
    }


@router.get("/workflows")
def workflows(request: Request, actor: Actor):
    settings = AutomationSettings()
    with factory(request)() as session:
        return [
            describe(session, settings, workflow) for workflow in WORKFLOWS.values()
        ]


@router.get("/workflows/{workflow_id}")
def workflow(request: Request, actor: Actor, workflow_id: str):
    with factory(request)() as session:
        return describe(session, AutomationSettings(), get_workflow(workflow_id))


@router.patch("/workflows/{workflow_id}")
def configure(request: Request, actor: Actor, workflow_id: str, data: WorkflowUpdate):
    item = get_workflow(workflow_id)
    with factory(request).begin() as session:
        command = insert(t.definitions).values(
            id=uuid4(),
            workflow=workflow_id,
            enabled=data.enabled,
            schedule=data.schedule or item.schedule,
            updated_at=datetime.now(UTC),
        )
        session.execute(
            command.on_conflict_do_update(
                index_elements=[t.definitions.c.workflow],
                set_={
                    "enabled": command.excluded.enabled,
                    "updated_at": command.excluded.updated_at,
                    "schedule": data.schedule
                    if data.schedule is not None
                    else t.definitions.c.schedule,
                },
            )
        )
        return describe(session, AutomationSettings(), item)


def submit(request, settings, workflow, payload, identity, key, trigger, event=None):
    try:
        return execution.run(
            factory(request), settings, workflow, payload, identity, key, trigger, event
        )
    except execution.Conflict as error:
        raise HTTPException(409, str(error)) from None


def service_identity(settings, workflow, source, authorization):
    identity = authenticate(authorization, settings, workflow, source)
    if identity is None:
        raise HTTPException(403, "Service credential is unauthorized")
    return f"service:{identity}"


@router.post("/workflows/{workflow_id}/run")
def manual(
    request: Request, actor: Actor, workflow_id: str, payload: RunInput, key: Key
):
    return submit(
        request,
        AutomationSettings(),
        get_workflow(workflow_id),
        payload,
        f"admin:{actor.id}",
        key,
        "manual",
    )


@router.post("/service/workflows/{workflow_id}/run")
def service(
    request: Request,
    workflow_id: str,
    payload: RunInput,
    key: Key,
    authorization: Authorization,
    scheduled: bool = False,
):
    settings, item = AutomationSettings(), get_workflow(workflow_id)
    identity = service_identity(settings, item, payload.source, authorization)
    return submit(
        request,
        settings,
        item,
        payload,
        identity,
        key,
        "scheduled" if scheduled else "manual",
    )


@router.post("/webhooks/{workflow_id}")
async def webhook(
    request: Request,
    workflow_id: str,
    authorization: Authorization,
    event_id: Annotated[str, Header(alias="X-Event-Id", max_length=128)],
    timestamp: Annotated[str, Header(alias="X-Timestamp", max_length=12)],
    signature: Annotated[str, Header(alias="X-Signature", max_length=71)],
):
    settings, item = AutomationSettings(), get_workflow(workflow_id)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > settings.max_webhook_bytes:
            raise HTTPException(413, "Webhook body too large")
        body.extend(chunk)
    if not verify(settings, workflow_id, event_id, timestamp, signature, bytes(body)):
        raise HTTPException(401, "Webhook verification failed")
    try:
        payload = RunInput.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "Invalid webhook payload") from None
    identity = service_identity(settings, item, payload.source, authorization)
    return await run_in_threadpool(
        submit,
        request,
        settings,
        item,
        payload,
        identity,
        event_id,
        "webhook",
        event_id,
    )


def owned_run(session, run_id, identity):
    row = (
        session.execute(
            select(t.runs).where(t.runs.c.id == run_id, t.runs.c.actor == identity)
        )
        .mappings()
        .first()
    )
    if row is None:
        raise HTTPException(404, "Run not found")
    return row


@router.get("/service/runs/{run_id}")
def service_run(
    request: Request,
    run_id: UUID,
    workflow_id: str,
    source: str,
    authorization: Authorization,
):
    identity = service_identity(
        AutomationSettings(), get_workflow(workflow_id), source, authorization
    )
    with factory(request)() as session:
        row = owned_run(session, run_id, identity)
        if row["source"] != source or row["workflow"] != workflow_id:
            raise HTTPException(404, "Run not found")
        return execution.public(row)


@router.get("/runs")
def history(
    request: Request,
    actor: Actor,
    source: Annotated[str, Query(pattern="^(operational|synthetic)$")],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    c = t.runs.c
    with factory(request)() as session:
        rows = session.execute(
            select(t.runs)
            .where(c.actor == f"admin:{actor.id}", c.source == source)
            .order_by(c.created_at.desc(), c.id)
            .limit(limit)
            .offset(offset)
        ).mappings()
        return [execution.public(row) for row in rows]


@router.get("/runs/{run_id}")
def run_detail(request: Request, actor: Actor, run_id: UUID):
    with factory(request)() as session:
        return execution.public(owned_run(session, run_id, f"admin:{actor.id}"))


@router.get("/runs/{run_id}/events")
def run_events(request: Request, actor: Actor, run_id: UUID):
    with factory(request)() as session:
        owned_run(session, run_id, f"admin:{actor.id}")
        return [
            dict(row)
            for row in session.execute(
                select(t.events)
                .where(t.events.c.run_id == run_id)
                .order_by(t.events.c.created_at, t.events.c.id)
                .limit(100)
            ).mappings()
        ]


@router.get("/reports")
def reports(request: Request, actor: Actor, source: Source, limit: Limit = 50):
    with factory(request)() as session:
        return [
            report_metadata(row)
            for row in session.execute(
                report_query(actor, source)
                .order_by(t.reports.c.created_at.desc())
                .limit(limit)
            ).mappings()
        ]


def report_query(actor, source):
    delegated = [
        f"service:{identity}"
        for identity, owner in AutomationSettings().service_admin_owners.items()
        if owner == actor.id
    ]
    return (
        select(t.reports)
        .join(t.runs, t.reports.c.run_id == t.runs.c.id)
        .where(
            t.reports.c.source == source,
            t.runs.c.actor.in_([f"admin:{actor.id}", *delegated]),
        )
    )


def report_metadata(row):
    return {key: value for key, value in row.items() if key != "contents"}


def owned_report(session, actor, source, report_id):
    report = (
        session.execute(report_query(actor, source).where(t.reports.c.id == report_id))
        .mappings()
        .first()
    )
    if report is None:
        raise HTTPException(404, "Report not found")
    return report


@router.get("/reports/{report_id}")
def report_detail(request: Request, actor: Actor, report_id: UUID, source: Source):
    with factory(request)() as session:
        return report_metadata(owned_report(session, actor, source, report_id))


@router.get("/reports/{report_id}/download")
def report_download(
    request: Request,
    actor: Actor,
    report_id: UUID,
    source: Source,
    format_name: Literal["json", "csv", "xlsx"] = "json",
):
    with factory(request)() as session:
        report = owned_report(session, actor, source, report_id)
        body, media_type = render(report["contents"], format_name)
    return Response(
        body,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{report_id}.{format_name}"',
            "Cache-Control": "no-store",
        },
    )


def inbox(actor, source):
    return t.deliveries.join(t.alerts, t.deliveries.c.alert_id == t.alerts.c.id), (
        t.deliveries.c.destination == f"admin:{actor.id}",
        t.deliveries.c.channel == "in_app",
        t.deliveries.c.dismissed_at.is_(None),
        t.alerts.c.source == source,
    )


@router.get("/notifications")
def notifications(request: Request, actor: Actor, source: Source, limit: Limit = 50):
    joined, where = inbox(actor, source)
    with factory(request)() as session:
        return [
            dict(row)
            for row in session.execute(
                select(t.deliveries, t.alerts.c.severity, t.alerts.c.details)
                .select_from(joined)
                .where(*where)
                .order_by(t.deliveries.c.created_at.desc())
                .limit(limit)
            ).mappings()
        ]


@router.get("/notifications/unread-count")
def unread(request: Request, actor: Actor, source: Source):
    joined, where = inbox(actor, source)
    with factory(request)() as session:
        return {
            "count": session.scalar(
                select(func.count())
                .select_from(joined)
                .where(*where, t.deliveries.c.read_at.is_(None))
            )
        }


def mark_notification(request, actor, source, notification_id, value):
    joined, where = inbox(actor, source)
    query = select(t.deliveries.c.id).select_from(joined).where(*where)
    with factory(request).begin() as session:
        row = session.execute(
            update(t.deliveries)
            .where(
                t.deliveries.c.id == notification_id,
                t.deliveries.c.id.in_(query),
            )
            .values(read_at=value)
            .returning(t.deliveries.c.id)
        ).first()
        if row is None:
            raise HTTPException(404, "Notification not found")
    return {"id": notification_id, "read": value is not None}


@router.post("/notifications/{notification_id}/read")
def read_notification(
    request: Request, actor: Actor, notification_id: UUID, source: Source
):
    return mark_notification(request, actor, source, notification_id, datetime.now(UTC))


@router.post("/notifications/{notification_id}/unread")
def unread_notification(
    request: Request, actor: Actor, notification_id: UUID, source: Source
):
    return mark_notification(request, actor, source, notification_id, None)


@router.get("/notification-preferences")
def preferences(request: Request, actor: Actor, source: Source):
    c = t.preferences.c
    with factory(request)() as session:
        value = session.scalar(
            select(c.enabled).where(c.actor == f"admin:{actor.id}", c.source == source)
        )
        return {"enabled": value is not False}


@router.patch("/notification-preferences")
def set_preferences(
    request: Request, actor: Actor, source: Source, data: PreferenceUpdate
):
    c = t.preferences.c
    with factory(request).begin() as session:
        command = insert(t.preferences).values(
            id=uuid4(), actor=f"admin:{actor.id}", source=source, enabled=data.enabled
        )
        session.execute(
            command.on_conflict_do_update(
                index_elements=[c.actor, c.source],
                set_={"enabled": command.excluded.enabled},
            )
        )
    return {"enabled": data.enabled}


@router.get("/monitoring/summary")
def monitoring(request: Request, actor: Actor, source: Source):
    c = t.runs.c
    owner = f"admin:{actor.id}"
    approval = agent_tables.approvals.c
    pipeline = pipeline_runs.c
    joined, inbox_scope = inbox(actor, source)
    with factory(request)() as session:
        rows = session.execute(
            select(c.status, func.count(), func.sum(c.retry_count))
            .where(c.actor == owner, c.source == source)
            .group_by(c.status)
        ).all()
        latency = session.scalar(
            select(func.avg(func.extract("epoch", c.finished_at - c.started_at))).where(
                c.actor == owner, c.source == source
            )
        )
        active = (
            session.scalar(
                select(func.count())
                .select_from(t.definitions)
                .where(t.definitions.c.enabled.is_(True))
            )
            if AutomationSettings().enabled
            else 0
        )
        alerts = visible_alerts(actor, source).subquery()
        count, suppressed = session.execute(
            select(
                func.count(), func.coalesce(func.sum(alerts.c.suppressed), 0)
            ).select_from(alerts)
        ).one()
        unread = session.scalar(
            select(func.count())
            .select_from(joined)
            .where(*inbox_scope, t.deliveries.c.read_at.is_(None))
        )
        pending = session.scalar(
            select(func.count())
            .select_from(agent_tables.approvals)
            .where(
                approval.owner_id == actor.id,
                approval.source_type == source.upper(),
                approval.status == "PENDING",
                approval.expires_at > func.now(),
            )
        )
        latest = session.scalar(
            select(func.max(pipeline.completed_at)).where(
                pipeline.source_type == source.upper(), pipeline.status == "SUCCESS"
            )
        )
    return {
        "runs_by_status": {status: count for status, count, _ in rows},
        "retry_count": sum(retries or 0 for _, _, retries in rows),
        "mean_execution_seconds": latency,
        "enabled_workflows": active,
        "alerts": count,
        "suppressed_duplicates": suppressed,
        "unread_notifications": unread,
        "pending_approvals": pending,
        "latest_successful_pipeline_at": latest,
        "scheduler_availability": "unknown",
    }


@router.post("/runs/{run_id}/retry")
def retry(request: Request, actor: Actor, run_id: UUID):
    identity = f"admin:{actor.id}"
    store = factory(request)
    with store() as session:
        owned_run(session, run_id, identity)
    try:
        return execution.retry(store, AutomationSettings(), run_id, identity)
    except execution.Conflict as error:
        raise HTTPException(409, str(error)) from None


def visible_alerts(actor, source):
    joined, where = inbox(actor, source)
    return select(t.alerts).where(
        t.alerts.c.id.in_(
            select(t.deliveries.c.alert_id).select_from(joined).where(*where)
        )
    )


@router.get("/alerts")
def alerts(request: Request, actor: Actor, source: Source, limit: Limit = 50):
    with factory(request)() as session:
        return [
            dict(row)
            for row in session.execute(
                visible_alerts(actor, source)
                .order_by(t.alerts.c.last_seen_at.desc())
                .limit(limit)
            ).mappings()
        ]


@router.get("/alerts/{alert_id}")
def alert_detail(request: Request, actor: Actor, alert_id: UUID, source: Source):
    with factory(request)() as session:
        row = (
            session.execute(
                visible_alerts(actor, source).where(t.alerts.c.id == alert_id)
            )
            .mappings()
            .first()
        )
        if row is None:
            raise HTTPException(404, "Alert not found")
        return dict(row)


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(request: Request, actor: Actor, alert_id: UUID, source: Source):
    joined, where = inbox(actor, source)
    query = (
        select(t.deliveries.c.id)
        .select_from(joined)
        .where(*where, t.deliveries.c.alert_id == alert_id)
    )
    with factory(request).begin() as session:
        updated = session.execute(
            update(t.deliveries)
            .where(t.deliveries.c.id.in_(query))
            .values(acknowledged_at=datetime.now(UTC))
        )
        if updated.rowcount == 0:
            raise HTTPException(404, "Alert not found")
    return {"id": alert_id, "acknowledged": True}
