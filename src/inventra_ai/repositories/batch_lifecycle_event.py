"""Insert and list batch history."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from inventra_ai.models import BatchLifecycleEvent
from inventra_ai.repositories.procurement import paginate
from inventra_ai.schemas.batch_lifecycle_event import BatchEventFilters


def append(session: Session, event: BatchLifecycleEvent) -> None:
    session.add(event)


def list_events(
    session: Session, batch_id: UUID, filters: BatchEventFilters
) -> tuple[list[BatchLifecycleEvent], int]:
    query = select(BatchLifecycleEvent).where(BatchLifecycleEvent.batch_id == batch_id)
    return paginate(
        session,
        query,
        BatchLifecycleEvent,
        filters,
        {"created_at": BatchLifecycleEvent.created_at},
    )
