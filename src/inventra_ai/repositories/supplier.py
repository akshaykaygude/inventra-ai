"""Supplier persistence and filtering."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from inventra_ai.models import Supplier
from inventra_ai.repositories.procurement import filter_equal, paginate, search
from inventra_ai.schemas.supplier import SupplierFilters

SORT_COLUMNS = {
    "code": Supplier.code,
    "name": func.lower(Supplier.name),
    "city": func.lower(Supplier.city),
    "created_at": Supplier.created_at,
    "updated_at": Supplier.updated_at,
}


def create(session: Session, record: Supplier) -> None:
    session.add(record)


def get(session: Session, record_id: UUID, *, lock: bool = False) -> Supplier | None:
    return session.get(
        Supplier, record_id, with_for_update=lock, populate_existing=lock
    )


def by_code(session: Session, code: str) -> Supplier | None:
    return session.scalar(select(Supplier).where(Supplier.code == code.strip().upper()))


def list_records(
    session: Session, filters: SupplierFilters
) -> tuple[list[Supplier], int]:
    query = search(
        select(Supplier),
        filters.search,
        Supplier.code,
        Supplier.name,
        Supplier.business_name,
    )
    query = filter_equal(
        query,
        filters,
        is_active=Supplier.is_active,
        country=Supplier.country,
        gstin=Supplier.gstin,
    )
    for field in ("city", "state"):
        value = getattr(filters, field)
        if value is not None:
            query = query.where(
                func.lower(getattr(Supplier, field)) == func.lower(value)
            )
    return paginate(session, query, Supplier, filters, SORT_COLUMNS)
