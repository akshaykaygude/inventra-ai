"""Supplier contact lifecycle and primary contact assignment."""

from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import Supplier, SupplierContact
from inventra_ai.repositories import supplier_contact as repository
from inventra_ai.repositories.procurement import update
from inventra_ai.schemas.supplier_contact import (
    SupplierContactCreate,
    SupplierContactResponse,
    SupplierContactUpdate,
)
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound, catalog_write
from inventra_ai.services.supplier import SupplierValidationError, get_supplier


def get_contact(
    session: Session, contact_id: UUID, *, lock: bool = False
) -> SupplierContact:
    record = repository.get(session, contact_id, lock=lock)
    if record is None:
        raise CatalogNotFound("Supplier contact not found")
    return record


def _validate(
    supplier: Supplier,
    *,
    active: bool,
    primary: bool,
    email: str | None,
    phone: str | None,
) -> None:
    if not email and not phone:
        raise SupplierValidationError("A contact requires an email or phone number")
    if active and not supplier.is_active:
        raise CatalogConflict("An active contact requires an active supplier")
    if primary and not active:
        raise CatalogConflict("An inactive contact cannot be primary")


def _clear_previous(
    session: Session, supplier_id: UUID, contact_id: UUID | None
) -> None:
    previous = repository.primary(session, supplier_id)
    if previous is not None and previous.id != contact_id:
        previous.is_primary = False
        session.flush()


def create_contact(
    session: Session, supplier_id: UUID, data: SupplierContactCreate
) -> SupplierContactResponse:
    with catalog_write(session):
        supplier = get_supplier(session, supplier_id, lock=True)
        _validate(
            supplier,
            active=data.is_active,
            primary=data.is_primary,
            email=data.email,
            phone=data.phone,
        )
        if data.is_primary:
            _clear_previous(session, supplier_id, None)
        record = SupplierContact(supplier_id=supplier_id, **data.model_dump())
        repository.create(session, record)
        session.flush()
        return SupplierContactResponse.model_validate(record)


def update_contact(
    session: Session, contact_id: UUID, data: SupplierContactUpdate
) -> SupplierContactResponse:
    with catalog_write(session):
        supplier_id = get_contact(session, contact_id).supplier_id
        supplier = get_supplier(session, supplier_id, lock=True)
        record = get_contact(session, contact_id, lock=True)
        changes = data.model_dump(exclude_unset=True)
        active = changes.get("is_active", record.is_active)
        if not active and "is_active" in changes:
            changes.setdefault("is_primary", False)
        primary = changes.get("is_primary", record.is_primary)
        _validate(
            supplier,
            active=active,
            primary=primary,
            email=changes.get("email", record.email),
            phone=changes.get("phone", record.phone),
        )
        if primary:
            _clear_previous(session, supplier_id, record.id)
        update(record, changes)
        session.flush()
        return SupplierContactResponse.model_validate(record)
