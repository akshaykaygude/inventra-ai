"""Product persistence and listing queries."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from inventra_ai.models import Product
from inventra_ai.schemas.product import ProductFilters

_sort_columns = {
    "name": func.lower(Product.name),
    "sku": Product.sku,
    "cost_price": Product.cost_price,
    "selling_price": Product.selling_price,
    "created_at": Product.created_at,
    "updated_at": Product.updated_at,
}


def create(session: Session, product: Product) -> Product:
    session.add(product)
    return product


def get(session: Session, product_id: UUID, *, lock: bool = False) -> Product | None:
    return session.get(Product, product_id, with_for_update=lock)


def by_sku(session: Session, sku: str) -> Product | None:
    return session.scalar(select(Product).where(Product.sku == sku.strip().upper()))


def by_barcode(session: Session, barcode: str) -> Product | None:
    return session.scalar(select(Product).where(Product.barcode == barcode))


def update(product: Product, changes: dict[str, object]) -> None:
    for field, value in changes.items():
        setattr(product, field, value)


def list_products(
    session: Session, filters: ProductFilters
) -> tuple[list[Product], int]:
    query = select(Product)
    if filters.search is not None:
        query = query.where(
            or_(
                *(
                    column.icontains(filters.search, autoescape=True)
                    for column in (
                        Product.name,
                        Product.sku,
                        Product.barcode,
                        Product.brand,
                    )
                )
            )
        )
    if filters.brand is not None:
        query = query.where(func.lower(Product.brand) == func.lower(filters.brand))
    for field in ("category_id", "is_active", "requires_expiry_tracking"):
        value = getattr(filters, field)
        if value is not None:
            query = query.where(getattr(Product, field) == value)
    if filters.min_price is not None:
        query = query.where(Product.selling_price >= filters.min_price)
    if filters.max_price is not None:
        query = query.where(Product.selling_price <= filters.max_price)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    column = _sort_columns[filters.sort_by]
    order = column.desc() if filters.sort_order == "desc" else column.asc()
    rows = session.scalars(
        query.order_by(order, Product.id)
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    )
    return list(rows), total
