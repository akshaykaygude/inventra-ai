"""Supplier terms, mapping lifecycle and preferred supplier assignment."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import Product, Supplier, SupplierProduct
from inventra_ai.repositories import supplier_product as repository
from inventra_ai.repositories.orders import PURCHASE, has_open
from inventra_ai.repositories.procurement import update
from inventra_ai.schemas.supplier_product import (
    SupplierProductCreate,
    SupplierProductResponse,
    SupplierProductUpdate,
)
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound, catalog_write
from inventra_ai.services.product import get_product
from inventra_ai.services.supplier import SupplierValidationError, get_supplier


def get_mapping(
    session: Session, mapping_id: UUID, *, lock: bool = False
) -> SupplierProduct:
    record = repository.get(session, mapping_id, lock=lock)
    if record is None:
        raise CatalogNotFound("Supplier product mapping not found")
    return record


def _validate(
    supplier: Supplier,
    product: Product,
    *,
    active: bool,
    preferred: bool,
    quantity: Decimal,
) -> None:
    if active and (not supplier.is_active or not product.is_active):
        raise CatalogConflict(
            "An active mapping requires an active supplier and product"
        )
    if preferred and not active:
        raise CatalogConflict("An inactive mapping cannot be preferred")
    if (
        product.unit_of_measure not in repository.FRACTIONAL_UNITS
        and quantity != quantity.to_integral_value()
    ):
        raise SupplierValidationError(
            "The product unit requires a whole minimum order quantity"
        )


def _clear_previous(
    session: Session, product_id: UUID, mapping_id: UUID | None
) -> None:
    previous = repository.preferred(session, product_id)
    if previous is not None and previous.id != mapping_id:
        previous.is_preferred = False
        session.flush()


def create_mapping(
    session: Session, supplier_id: UUID, data: SupplierProductCreate
) -> SupplierProductResponse:
    with catalog_write(session):
        # Global order: product, then category or supplier, then dependent records.
        product = get_product(session, data.product_id, lock=True)
        supplier = get_supplier(session, supplier_id, lock=True)
        if repository.by_pair(session, supplier_id, product.id) is not None:
            raise CatalogConflict("This supplier already has a mapping to the product")
        _validate(
            supplier,
            product,
            active=data.is_active,
            preferred=data.is_preferred,
            quantity=data.minimum_order_quantity,
        )
        if data.is_preferred:
            _clear_previous(session, product.id, None)
        record = SupplierProduct(supplier_id=supplier_id, **data.model_dump())
        repository.create(session, record)
        session.flush()
        return SupplierProductResponse.model_validate(record)


def update_mapping(
    session: Session, mapping_id: UUID, data: SupplierProductUpdate
) -> SupplierProductResponse:
    with catalog_write(session):
        existing = get_mapping(session, mapping_id)
        product = get_product(session, existing.product_id, lock=True)
        supplier = get_supplier(session, existing.supplier_id, lock=True)
        record = get_mapping(session, mapping_id, lock=True)
        changes = data.model_dump(exclude_unset=True)
        active = changes.get("is_active", record.is_active)
        if (
            record.is_active
            and not active
            and has_open(session, PURCHASE, mapping_id=mapping_id)
        ):
            raise CatalogConflict(
                "Resolve open purchase orders using this mapping first"
            )
        if not active and "is_active" in changes:
            changes.setdefault("is_preferred", False)
        preferred = changes.get("is_preferred", record.is_preferred)
        _validate(
            supplier,
            product,
            active=active,
            preferred=preferred,
            quantity=changes.get(
                "minimum_order_quantity", record.minimum_order_quantity
            ),
        )
        if preferred:
            _clear_previous(session, product.id, record.id)
        update(record, changes)
        session.flush()
        return SupplierProductResponse.model_validate(record)
