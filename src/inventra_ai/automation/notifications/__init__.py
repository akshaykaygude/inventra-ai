"""Persist internal alerts and notification intent."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import insert, select, update

from inventra_ai.automation import tables as t

SEVERITY = {"INFO": 0, "WARNING": 1, "HIGH": 2, "CRITICAL": 3}


def alert(
    session,
    settings,
    run_id,
    workflow,
    source,
    kind,
    entity,
    severity,
    details,
    owner=None,
):
    # The engine serializes executions of each workflow and source.
    fingerprint = alert_fingerprint(workflow, source, kind, entity, owner)
    columns = t.alerts.c
    existing = (
        session.execute(
            select(t.alerts).where(columns.fingerprint == fingerprint).with_for_update()
        )
        .mappings()
        .first()
    )
    now = datetime.now(UTC)
    if existing is None:
        alert_id = uuid4()
        session.execute(
            insert(t.alerts).values(
                id=alert_id,
                run_id=run_id,
                source=source,
                fingerprint=fingerprint,
                severity=severity,
                details=details,
                last_seen_at=now,
                notified_at=now,
            )
        )
        notify = True
    else:
        alert_id = existing["id"]
        escalated = SEVERITY[severity] > SEVERITY[existing["severity"]]
        cooldown = timedelta(seconds=settings.alert_cooldown_seconds)
        notify = (
            escalated
            or existing["resolved_at"] is not None
            or now - existing["notified_at"] >= cooldown
        )
        values = dict(
            run_id=run_id,
            details=details,
            severity=severity,
            last_seen_at=now,
            resolved_at=None,
        )
        if notify:
            values["notified_at"] = now
        else:
            values["suppressed"] = columns.suppressed + 1
        session.execute(update(t.alerts).where(columns.id == alert_id).values(**values))
    if notify and owner is not None:
        config = t.preferences.c
        enabled = session.scalar(
            select(config.enabled).where(config.actor == owner, config.source == source)
        )
        if enabled is not False:
            session.execute(
                insert(t.deliveries).values(
                    id=uuid4(),
                    alert_id=alert_id,
                    destination=owner,
                    channel="in_app",
                    status="DELIVERED",
                )
            )
    destination = settings.email_workflow_destinations.get(workflow)
    if (
        notify
        and settings.external_delivery
        and destination in settings.notification_destinations
    ):
        session.execute(
            insert(t.deliveries).values(
                id=uuid4(),
                alert_id=alert_id,
                destination=destination,
                channel="smtp",
                status="QUEUED",
            )
        )
    return alert_id, notify


def alert_fingerprint(workflow, source, kind, entity, owner):
    return sha256(f"{workflow}:{source}:{kind}:{entity}:{owner}".encode()).hexdigest()


def resolve_missing(session, run_id, workflow, source, actor, active):
    a, r = t.alerts.c, t.runs.c
    candidates = (
        select(a.id)
        .join(t.runs, r.id == a.run_id)
        .where(
            r.workflow == workflow,
            a.source == source,
            r.actor == actor,
            a.resolved_at.is_(None),
            a.fingerprint.not_in(active),
        )
    )
    resolved = session.scalars(
        update(t.alerts)
        .where(a.id.in_(candidates))
        .values(resolved_at=datetime.now(UTC))
        .returning(a.id)
    ).all()
    if resolved:
        session.execute(
            insert(t.events).values(
                id=uuid4(),
                run_id=run_id,
                kind="ALERTS_RESOLVED",
                details={"count": len(resolved)},
            )
        )
