"""Zone transactions and ancestry locking."""

from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import StorageZone, Warehouse
from inventra_ai.repositories import inventory_balance
from inventra_ai.repositories import storage_zone as repository
from inventra_ai.repositories.location import update
from inventra_ai.schemas.storage_zone import (
    StorageZoneCreate,
    StorageZoneResponse,
    StorageZoneUpdate,
)
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound, catalog_write
from inventra_ai.services.location import validate_update
from inventra_ai.services.warehouse import get_warehouse


def get_zone(session: Session, zone_id: UUID, *, lock: bool = False) -> StorageZone:
    zone = repository.get(session, zone_id, lock=lock)
    if zone is None:
        raise CatalogNotFound("Storage zone not found")
    return zone


def lock_zone_lineage(session: Session, zone_id: UUID) -> tuple[Warehouse, StorageZone]:
    """Lock warehouse first, then zone. Parent identifiers are immutable."""
    warehouse_id = repository.warehouse_id(session, zone_id)
    if warehouse_id is None:
        raise CatalogNotFound("Storage zone not found")
    warehouse = get_warehouse(session, warehouse_id, lock=True)
    return warehouse, get_zone(session, zone_id, lock=True)


def create_zone(
    session: Session, warehouse_id: UUID, data: StorageZoneCreate
) -> StorageZoneResponse:
    with catalog_write(session):
        warehouse = get_warehouse(session, warehouse_id, lock=True)
        if data.is_active and not warehouse.is_active:
            raise CatalogConflict("An active zone requires an active warehouse")
        zone = repository.create(
            session, StorageZone(warehouse_id=warehouse_id, **data.model_dump())
        )
        session.flush()
        return StorageZoneResponse.model_validate(zone)


def update_zone(
    session: Session, zone_id: UUID, data: StorageZoneUpdate
) -> StorageZoneResponse:
    with catalog_write(session):
        warehouse, zone = lock_zone_lineage(session, zone_id)
        active = zone.is_active if data.is_active is None else data.is_active
        if (
            zone.is_active
            and not active
            and inventory_balance.has_stock(session, zone_id=zone_id)
        ):
            raise CatalogConflict(
                "Resolve physical stock before deactivating this zone"
            )
        if active and not warehouse.is_active:
            raise CatalogConflict("An active zone requires an active warehouse")
        if (
            not active
            and zone.is_active
            and repository.has_active_bins(session, zone_id)
        ):
            raise CatalogConflict(
                "Deactivate active bins before deactivating this zone"
            )
        changes = data.model_dump(exclude_unset=True)
        validate_update(zone, changes, StorageZoneCreate)
        update(zone, changes)
        session.flush()
        return StorageZoneResponse.model_validate(zone)
