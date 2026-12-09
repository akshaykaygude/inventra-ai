"""Admin-only category endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories.category import list_categories
from inventra_ai.schemas.catalog import PageFilters
from inventra_ai.schemas.category import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    PaginatedCategoryResponse,
)
from inventra_ai.services import category as service

router = APIRouter(
    prefix="/categories",
    tags=["categories"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("", status_code=201)
def create(request: Request, data: CategoryCreate) -> CategoryResponse:
    with db_session(request) as session:
        return service.create_category(session, data)


@router.get("")
def list_all(
    request: Request, filters: Annotated[PageFilters, Query()]
) -> PaginatedCategoryResponse:
    with db_session(request) as session:
        categories, total = list_categories(session, filters)
        return PaginatedCategoryResponse(
            items=[
                CategoryResponse.model_validate(category) for category in categories
            ],
            page=filters.page,
            page_size=filters.page_size,
            total=total,
            total_pages=(total + filters.page_size - 1) // filters.page_size,
        )


@router.get("/{category_id}")
def get(request: Request, category_id: UUID) -> CategoryResponse:
    with db_session(request) as session:
        return CategoryResponse.model_validate(
            service.get_category(session, category_id)
        )


@router.patch("/{category_id}")
def update(
    request: Request, category_id: UUID, data: CategoryUpdate
) -> CategoryResponse:
    with db_session(request) as session:
        return service.update_category(session, category_id, data)


@router.post("/{category_id}/deactivate")
def deactivate(request: Request, category_id: UUID) -> CategoryResponse:
    return update(request, category_id, CategoryUpdate(is_active=False))


@router.post("/{category_id}/activate")
def activate(request: Request, category_id: UUID) -> CategoryResponse:
    return update(request, category_id, CategoryUpdate(is_active=True))
