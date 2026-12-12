"""Send a bounded queue of already-persisted, approved SMTP intents."""

from sqlalchemy import select, update

from inventra_ai.automation import tables as t
from inventra_ai.automation.notifications.providers import Message, SMTPProvider


def dispatch(factory, settings, maximum=20, provider=None):
    if not settings.external_delivery:
        return {"disabled": True, "attempted": 0}
    provider = provider or SMTPProvider(settings)
    statuses = {}
    for _ in range(min(maximum, 100)):
        c = t.deliveries.c
        with factory.begin() as session:
            row = (
                session.execute(
                    select(t.deliveries, t.alerts.c.severity)
                    .join(t.alerts, t.alerts.c.id == c.alert_id)
                    .where(c.channel == "smtp", c.status == "QUEUED")
                    .order_by(c.created_at, c.id)
                    .limit(1)
                    .with_for_update(of=t.deliveries, skip_locked=True)
                )
                .mappings()
                .first()
            )
            if row is None:
                break
            session.execute(
                update(t.deliveries).where(c.id == row["id"]).values(status="SENDING")
            )
        # Record SENDING before opening a socket. If the process exits, an
        # operator must reconcile the uncertain outcome before resubmission.
        result = provider.deliver(
            Message(
                row["destination"],
                f"Inventra alert ({row['severity']})",
                f"Review alert {row['alert_id']} in Inventra.",
            )
        )
        with factory.begin() as session:
            session.execute(
                update(t.deliveries)
                .where(c.id == row["id"])
                .values(status=result.status)
            )
        statuses[result.status] = statuses.get(result.status, 0) + 1
    return {
        "disabled": False,
        "attempted": sum(statuses.values()),
        "statuses": statuses,
    }
