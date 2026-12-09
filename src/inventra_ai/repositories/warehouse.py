"""Warehouse queries."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from inventra_ai.models import StorageZone, Warehouse
from inventra_ai.repositories.location import list_page
from inventra_ai.schemas.warehouse import WarehouseFilters


def create(session: Session, record: Warehouse) -> Warehouse:
    session.add(record)
    return record


def get(
    session: Session, warehouse_id: UUID, *, lock: bool = False
) -> Warehouse | None:
    return session.get(
        Warehouse, warehouse_id, with_for_update=lock, populate_existing=lock
    )


def by_code(session: Session, code: str) -> Warehouse | None:
    return session.scalar(
        select(Warehouse).where(Warehouse.code == code.strip().upper())
    )


def has_active_zones(session: Session, warehouse_id: UUID) -> bool:
    query = select(StorageZone.id).where(
        StorageZone.warehouse_id == warehouse_id, StorageZone.is_active.is_(True)
    )
    return bool(session.scalar(select(query.exists())))


def list_warehouses(
    session: Session, filters: WarehouseFilters
) -> tuple[list[Warehouse], int]:
    query = select(Warehouse)
    for column, value in (
        (Warehouse.city, filters.city),
        (Warehouse.state, filters.state),
    ):
        if value is not None:
            query = query.where(func.lower(column) == func.lower(value))
    if filters.country is not None:
        query = query.where(Warehouse.country == filters.country)
    return list_page(
        session,
        Warehouse,
        query,
        filters,
        (Warehouse.city, Warehouse.state, Warehouse.postal_code),
    )
