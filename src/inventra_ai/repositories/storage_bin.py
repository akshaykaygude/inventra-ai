"""Storage bin queries with eager loading for location identifiers."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from inventra_ai.models import StorageBin, StorageZone
from inventra_ai.repositories.location import list_page
from inventra_ai.schemas.storage_bin import StorageBinFilters

_location = joinedload(StorageBin.zone).joinedload(StorageZone.warehouse)


def create(session: Session, record: StorageBin) -> StorageBin:
    session.add(record)
    return record


def get(session: Session, bin_id: UUID, *, lock: bool = False) -> StorageBin | None:
    if lock:
        return session.get(
            StorageBin, bin_id, with_for_update=True, populate_existing=True
        )
    return session.get(StorageBin, bin_id, options=[_location])


def zone_id(session: Session, bin_id: UUID) -> UUID | None:
    return session.scalar(select(StorageBin.zone_id).where(StorageBin.id == bin_id))


def by_code(session: Session, zone_id: UUID, code: str) -> StorageBin | None:
    return session.scalar(
        select(StorageBin)
        .options(_location)
        .where(StorageBin.zone_id == zone_id, StorageBin.code == code.strip().upper())
    )


def list_bins(
    session: Session, zone_id: UUID, filters: StorageBinFilters
) -> tuple[list[StorageBin], int]:
    query = select(StorageBin).options(_location).where(StorageBin.zone_id == zone_id)
    for column, value in (
        (StorageBin.aisle, filters.aisle),
        (StorageBin.rack, filters.rack),
        (StorageBin.shelf, filters.shelf),
    ):
        if value is not None:
            query = query.where(func.lower(column) == func.lower(value))
    return list_page(
        session,
        StorageBin,
        query,
        filters,
        (StorageBin.aisle, StorageBin.rack, StorageBin.shelf),
    )
