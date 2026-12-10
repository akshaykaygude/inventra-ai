"""SupplierContact persistence and filtering."""

from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from inventra_ai.models import SupplierContact
from inventra_ai.repositories.procurement import filter_equal, paginate, search
from inventra_ai.schemas.supplier_contact import SupplierContactFilters

SORT_COLUMNS = {
    "full_name": func.lower(SupplierContact.full_name),
    "created_at": SupplierContact.created_at,
    "updated_at": SupplierContact.updated_at,
}


def create(session: Session, record: SupplierContact) -> None:
    session.add(record)


def get(
    session: Session, record_id: UUID, *, lock: bool = False
) -> SupplierContact | None:
    return session.get(
        SupplierContact, record_id, with_for_update=lock, populate_existing=lock
    )


def has_active(session: Session, supplier_id: UUID) -> bool:
    return bool(
        session.scalar(
            select(
                exists().where(
                    SupplierContact.supplier_id == supplier_id,
                    SupplierContact.is_active,
                )
            )
        )
    )


def primary(session: Session, supplier_id: UUID) -> SupplierContact | None:
    return session.scalar(
        select(SupplierContact).where(
            SupplierContact.supplier_id == supplier_id,
            SupplierContact.is_active,
            SupplierContact.is_primary,
        )
    )


def list_records(
    session: Session, supplier_id: UUID, filters: SupplierContactFilters
) -> tuple[list[SupplierContact], int]:
    query = select(SupplierContact).where(SupplierContact.supplier_id == supplier_id)
    query = search(
        query,
        filters.search,
        SupplierContact.full_name,
        SupplierContact.designation,
        SupplierContact.email,
        SupplierContact.phone,
    )
    query = filter_equal(
        query,
        filters,
        is_active=SupplierContact.is_active,
        is_primary=SupplierContact.is_primary,
    )
    return paginate(session, query, SupplierContact, filters, SORT_COLUMNS)
