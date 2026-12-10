"""SupplierProduct persistence and filtering."""

from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, contains_eager

from inventra_ai.models import Product, SupplierProduct
from inventra_ai.repositories.procurement import filter_equal, paginate, search
from inventra_ai.schemas.supplier_product import SupplierProductFilters

SORT_COLUMNS = {
    key: getattr(SupplierProduct, key)
    for key in (
        "purchase_price",
        "lead_time_days",
        "supplier_sku",
        "created_at",
        "updated_at",
    )
}


def create(session: Session, record: SupplierProduct) -> None:
    session.add(record)


def get(
    session: Session, record_id: UUID, *, lock: bool = False
) -> SupplierProduct | None:
    return session.get(
        SupplierProduct, record_id, with_for_update=lock, populate_existing=lock
    )


def by_pair(
    session: Session, supplier_id: UUID, product_id: UUID
) -> SupplierProduct | None:
    return session.scalar(
        select(SupplierProduct).where(
            SupplierProduct.supplier_id == supplier_id,
            SupplierProduct.product_id == product_id,
        )
    )


def has_active(
    session: Session, *, supplier_id: UUID | None = None, product_id: UUID | None = None
) -> bool:
    query = exists().where(SupplierProduct.is_active)
    if supplier_id is not None:
        query = query.where(SupplierProduct.supplier_id == supplier_id)
    if product_id is not None:
        query = query.where(SupplierProduct.product_id == product_id)
    return bool(session.scalar(select(query)))


def has_fractional_quantity(session: Session, product_id: UUID) -> bool:
    quantity = SupplierProduct.minimum_order_quantity
    return bool(
        session.scalar(
            select(
                exists().where(
                    SupplierProduct.product_id == product_id,
                    quantity != func.trunc(quantity),
                )
            )
        )
    )


FRACTIONAL_UNITS = frozenset({"g", "kg", "ml", "l"})


def preferred(session: Session, product_id: UUID) -> SupplierProduct | None:
    return session.scalar(
        select(SupplierProduct).where(
            SupplierProduct.product_id == product_id,
            SupplierProduct.is_active,
            SupplierProduct.is_preferred,
        )
    )


def list_records(
    session: Session,
    filters: SupplierProductFilters,
    *,
    supplier_id: UUID | None = None,
    product_id: UUID | None = None,
) -> tuple[list[SupplierProduct], int]:
    query = (
        select(SupplierProduct)
        .join(SupplierProduct.product)
        .join(SupplierProduct.supplier)
    )
    if supplier_id is not None:
        query = query.where(SupplierProduct.supplier_id == supplier_id)
    if product_id is not None:
        query = query.where(SupplierProduct.product_id == product_id)
    query = search(
        query,
        filters.search,
        SupplierProduct.supplier_sku,
        Product.name,
        Product.sku,
        Product.barcode,
    )
    query = filter_equal(
        query,
        filters,
        supplier_id=SupplierProduct.supplier_id,
        product_id=SupplierProduct.product_id,
        currency=SupplierProduct.currency,
        is_preferred=SupplierProduct.is_preferred,
        is_active=SupplierProduct.is_active,
    )
    if filters.min_purchase_price is not None:
        query = query.where(
            SupplierProduct.purchase_price >= filters.min_purchase_price
        )
    if filters.max_purchase_price is not None:
        query = query.where(
            SupplierProduct.purchase_price <= filters.max_purchase_price
        )
    if filters.max_lead_time_days is not None:
        query = query.where(
            SupplierProduct.lead_time_days <= filters.max_lead_time_days
        )
    query = query.options(
        contains_eager(SupplierProduct.product),
        contains_eager(SupplierProduct.supplier),
    )
    return paginate(session, query, SupplierProduct, filters, SORT_COLUMNS)
