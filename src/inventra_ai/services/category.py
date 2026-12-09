"""Category business operations."""

from uuid import UUID

from sqlalchemy.orm import Session

from inventra_ai.models import Category
from inventra_ai.repositories import category as repository
from inventra_ai.schemas.category import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
)
from inventra_ai.services.catalog import CatalogConflict, CatalogNotFound, catalog_write


def get_category(
    session: Session, category_id: UUID, *, lock: bool = False
) -> Category:
    category = repository.get(session, category_id, lock=lock)
    if category is None:
        raise CatalogNotFound("Category not found")
    return category


def create_category(session: Session, data: CategoryCreate) -> CategoryResponse:
    with catalog_write(session):
        category = repository.create(session, Category(**data.model_dump()))
        session.flush()
        return CategoryResponse.model_validate(category)


def update_category(
    session: Session, category_id: UUID, data: CategoryUpdate
) -> CategoryResponse:
    with catalog_write(session):
        category = get_category(session, category_id, lock=True)
        if (
            data.is_active is False
            and category.is_active
            and repository.has_active_products(session, category.id)
        ):
            raise CatalogConflict(
                "Deactivate or move active products before this category"
            )
        repository.update(category, data.model_dump(exclude_unset=True))
        session.flush()
        return CategoryResponse.model_validate(category)
