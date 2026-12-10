"""Shared catalog transaction and business errors."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

_conflicts = {
    "uq_customer_code": "A customer with this code already exists",
    "uq_purchase_item_product": "This product is already on the purchase order",
    "uq_sales_item_product": "This product is already on the sales order",
    "uq_reorder_policy_scope": "This product already has a policy in this warehouse",
    "uq_product_batches_number": "This product already has a batch with this number",
    "fk_product_batches_product": "The product changed during the operation",
    "fk_product_batches_supplier_product": "The supplier mapping changed",
    "uq_suppliers_code": "A supplier with this code already exists",
    "uq_supplier_contacts_active_primary": "A primary contact already exists",
    "uq_supplier_products_pair": "This supplier already has a mapping to the product",
    "uq_supplier_products_active_preferred": "A preferred supplier already exists",
    "fk_supplier_contacts_supplier": "The supplier changed during the operation",
    "fk_supplier_products_supplier": "The supplier changed during the operation",
    "fk_supplier_products_product": "The product changed during the operation",
    "uq_categories_name_ci": "A category with this name already exists",
    "uq_products_sku": "A product with this SKU already exists",
    "uq_products_barcode": "A product with this barcode already exists",
    "fk_products_category": "The product category changed during the operation",
    "uq_warehouses_code": "A warehouse with this code already exists",
    "uq_storage_zones_warehouse_code": "A zone with this code already exists here",
    "uq_storage_bins_zone_code": "This zone already has a bin with this code",
    "fk_storage_zones_warehouse": "The warehouse changed during the operation",
    "fk_storage_bins_zone": "The storage zone changed during the operation",
}


class CatalogNotFound(Exception):
    """A requested catalog record does not exist."""


class CatalogConflict(Exception):
    """A catalog record conflicts with existing data or business rules."""


class CatalogValidationError(Exception):
    """A write would produce invalid catalog data."""


@contextmanager
def catalog_write(session: Session) -> Iterator[None]:
    """Commit atomically and translate known constraints after rollback."""
    try:
        with session.begin():
            yield
    except IntegrityError as error:
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        if constraint in _conflicts:
            raise CatalogConflict(_conflicts[constraint]) from None
        raise
