"""Bin transactions and derived identifiers."""

from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import StorageBin, StorageZone, Warehouse
from inventra_ai.repositories import inventory_balance
from inventra_ai.repositories import storage_bin as repository
from inventra_ai.repositories.location import update
from inventra_ai.schemas.storage_bin import (
    StorageBinCreate,
    StorageBinResponse,
    StorageBinUpdate,
)
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound, catalog_write
from inventra_ai.services.storage_zone import lock_zone_lineage


def get_bin(session: Session, bin_id: UUID, *, lock: bool = False) -> StorageBin:
    storage_bin = repository.get(session, bin_id, lock=lock)
    if storage_bin is None:
        raise CatalogNotFound("Storage bin not found")
    return storage_bin


def _require_active_parents(
    warehouse: Warehouse, zone: StorageZone, active: bool
) -> None:
    if active and not (warehouse.is_active and zone.is_active):
        raise CatalogConflict("An active bin requires an active zone and warehouse")


def create_bin(
    session: Session, zone_id: UUID, data: StorageBinCreate
) -> StorageBinResponse:
    with catalog_write(session):
        warehouse, zone = lock_zone_lineage(session, zone_id)
        _require_active_parents(warehouse, zone, data.is_active)
        storage_bin = repository.create(
            session, StorageBin(zone=zone, **data.model_dump())
        )
        session.flush()
        return StorageBinResponse.model_validate(storage_bin)


def update_bin(
    session: Session, bin_id: UUID, data: StorageBinUpdate
) -> StorageBinResponse:
    with catalog_write(session):
        zone_id = repository.zone_id(session, bin_id)
        if zone_id is None:
            raise CatalogNotFound("Storage bin not found")
        warehouse, zone = lock_zone_lineage(session, zone_id)
        storage_bin = get_bin(session, bin_id, lock=True)
        active = storage_bin.is_active if data.is_active is None else data.is_active
        if (
            storage_bin.is_active
            and not active
            and inventory_balance.has_stock(session, bin_id=bin_id)
        ):
            raise CatalogConflict("Resolve physical stock before deactivating this bin")
        _require_active_parents(warehouse, zone, active)
        update(storage_bin, data.model_dump(exclude_unset=True))
        session.flush()
        return StorageBinResponse.model_validate(storage_bin)
