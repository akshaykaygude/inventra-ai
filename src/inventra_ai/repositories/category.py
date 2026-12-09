"""Category persistence and listing queries."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from inventra_ai.models import Category, Product
from inventra_ai.schemas.catalog import PageFilters


def create(session: Session, category: Category) -> Category:
    session.add(category)
    return category


def get(session: Session, category_id: UUID, *, lock: bool = False) -> Category | None:
    return session.get(Category, category_id, with_for_update=lock)


def by_name(session: Session, name: str) -> Category | None:
    return session.scalar(
        select(Category).where(func.lower(Category.name) == (func.lower(name.strip())))
    )


def update(category: Category, changes: dict[str, object]) -> None:
    for field, value in changes.items():
        setattr(category, field, value)


def has_active_products(session: Session, category_id: UUID) -> bool:
    active_products = select(Product.id).where(
        Product.category_id == category_id, Product.is_active.is_(True)
    )
    return bool(session.scalar(select(active_products.exists())))


def list_categories(
    session: Session, filters: PageFilters
) -> tuple[list[Category], int]:
    query = select(Category)
    if filters.search is not None:
        query = query.where(Category.name.icontains(filters.search, autoescape=True))
    if filters.is_active is not None:
        query = query.where(Category.is_active == filters.is_active)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(
        query.order_by(func.lower(Category.name), Category.id)
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    )
    return list(rows), total
