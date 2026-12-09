"""Storage zone queries."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from inventra_ai.models import StorageBin, StorageZone
from inventra_ai.repositories.location import list_page
from inventra_ai.schemas.storage_zone import StorageZoneFilters


def create(session: Session, record: StorageZone) -> StorageZone:
    session.add(record)
    return record


def get(session: Session, zone_id: UUID, *, lock: bool = False) -> StorageZone | None:
    return session.get(
        StorageZone, zone_id, with_for_update=lock, populate_existing=lock
    )


def warehouse_id(session: Session, zone_id: UUID) -> UUID | None:
    return session.scalar(
        select(StorageZone.warehouse_id).where(StorageZone.id == zone_id)
    )


def by_code(session: Session, warehouse_id: UUID, code: str) -> StorageZone | None:
    return session.scalar(
        select(StorageZone).where(
            StorageZone.warehouse_id == warehouse_id,
            StorageZone.code == code.strip().upper(),
        )
    )


def has_active_bins(session: Session, zone_id: UUID) -> bool:
    query = select(StorageBin.id).where(
        StorageBin.zone_id == zone_id, StorageBin.is_active.is_(True)
    )
    return bool(session.scalar(select(query.exists())))


def list_zones(
    session: Session, warehouse_id: UUID, filters: StorageZoneFilters
) -> tuple[list[StorageZone], int]:
    query = select(StorageZone).where(StorageZone.warehouse_id == warehouse_id)
    if filters.storage_type is not None:
        query = query.where(StorageZone.storage_type == filters.storage_type)
    return list_page(session, StorageZone, query, filters)
