"""Supplier lifecycle and master data operations."""

from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import Supplier
from inventra_ai.repositories import supplier as repository
from inventra_ai.repositories import supplier_contact, supplier_product
from inventra_ai.repositories.orders import PURCHASE, has_open
from inventra_ai.repositories.procurement import update
from inventra_ai.schemas.supplier import (
    SupplierCreate,
    SupplierResponse,
    SupplierUpdate,
)
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound, catalog_write


class SupplierValidationError(Exception):
    """A write would produce invalid supplier data."""


def require_supplier(supplier: Supplier | None) -> Supplier:
    if supplier is None:
        raise CatalogNotFound("Supplier not found")
    return supplier


def get_supplier(
    session: Session, supplier_id: UUID, *, lock: bool = False
) -> Supplier:
    return require_supplier(repository.get(session, supplier_id, lock=lock))


def validate_tax(country: str, gstin: str | None) -> None:
    if gstin is not None and country != "IN":
        raise SupplierValidationError("GSTIN is only applicable to Indian suppliers")


def create_supplier(session: Session, data: SupplierCreate) -> SupplierResponse:
    with catalog_write(session):
        validate_tax(data.country, data.gstin)
        record = Supplier(**data.model_dump())
        repository.create(session, record)
        session.flush()
        return SupplierResponse.model_validate(record)


def update_supplier(
    session: Session, supplier_id: UUID, data: SupplierUpdate
) -> SupplierResponse:
    with catalog_write(session):
        record = get_supplier(session, supplier_id, lock=True)
        changes = data.model_dump(exclude_unset=True)
        validate_tax(
            changes.get("country", record.country), changes.get("gstin", record.gstin)
        )
        if changes.get("is_active") is False and record.is_active:
            if has_open(session, PURCHASE, party_id=supplier_id):
                raise CatalogConflict(
                    "Resolve the supplier's open purchase orders first"
                )
            if supplier_contact.has_active(
                session, supplier_id
            ) or supplier_product.has_active(session, supplier_id=supplier_id):
                raise CatalogConflict(
                    "Deactivate the supplier's active contacts and mappings first"
                )
        update(record, changes)
        session.flush()
        return SupplierResponse.model_validate(record)
