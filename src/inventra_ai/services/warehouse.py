"""Warehouse transactions and lifecycle."""

from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import Warehouse
from inventra_ai.repositories import inventory_balance
from inventra_ai.repositories import warehouse as repository
from inventra_ai.repositories.location import update
from inventra_ai.repositories.orders import product_or_warehouse_has_open
from inventra_ai.schemas.warehouse import (
    WarehouseCreate,
    WarehouseResponse,
    WarehouseUpdate,
)
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound, catalog_write
from inventra_ai.services.location import validate_update


def require_warehouse(warehouse: Warehouse | None) -> Warehouse:
    if warehouse is None:
        raise CatalogNotFound("Warehouse not found")
    return warehouse


def get_warehouse(
    session: Session, warehouse_id: UUID, *, lock: bool = False
) -> Warehouse:
    return require_warehouse(repository.get(session, warehouse_id, lock=lock))


def create_warehouse(session: Session, data: WarehouseCreate) -> WarehouseResponse:
    with catalog_write(session):
        warehouse = repository.create(session, Warehouse(**data.model_dump()))
        session.flush()
        return WarehouseResponse.model_validate(warehouse)


def update_warehouse(
    session: Session, warehouse_id: UUID, data: WarehouseUpdate
) -> WarehouseResponse:
    with catalog_write(session):
        warehouse = get_warehouse(session, warehouse_id, lock=True)
        if (
            data.is_active is False
            and warehouse.is_active
            and product_or_warehouse_has_open(session, warehouse_id=warehouse_id)
        ):
            raise CatalogConflict(
                "Resolve the warehouse's open orders before deactivation"
            )
        if (
            data.is_active is False
            and warehouse.is_active
            and inventory_balance.has_stock(session, warehouse_id=warehouse_id)
        ):
            raise CatalogConflict(
                "Resolve physical stock before deactivating the warehouse"
            )
        if (
            data.is_active is False
            and warehouse.is_active
            and repository.has_active_zones(session, warehouse_id)
        ):
            raise CatalogConflict(
                "Deactivate active zones before deactivating this warehouse"
            )
        changes = data.model_dump(exclude_unset=True)
        validate_update(warehouse, changes, WarehouseCreate)
        update(warehouse, changes)
        session.flush()
        return WarehouseResponse.model_validate(warehouse)
