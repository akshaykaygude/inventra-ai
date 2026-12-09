"""Admin-only product endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import product as repository
from inventra_ai.schemas.catalog import Barcode, Sku
from inventra_ai.schemas.product import (
    PaginatedProductResponse,
    ProductCreate,
    ProductFilters,
    ProductResponse,
    ProductUpdate,
)
from inventra_ai.services import product as service

router = APIRouter(
    prefix="/products",
    tags=["products"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("", status_code=201)
def create(request: Request, data: ProductCreate) -> ProductResponse:
    with db_session(request) as session:
        return service.create_product(session, data)


@router.get("")
def list_all(
    request: Request, filters: Annotated[ProductFilters, Query()]
) -> PaginatedProductResponse:
    with db_session(request) as session:
        products, total = repository.list_products(session, filters)
        return PaginatedProductResponse(
            items=[ProductResponse.model_validate(product) for product in products],
            page=filters.page,
            page_size=filters.page_size,
            total=total,
            total_pages=(total + filters.page_size - 1) // filters.page_size,
        )


@router.get("/sku/{sku}")
def by_sku(request: Request, sku: Sku) -> ProductResponse:
    with db_session(request) as session:
        return ProductResponse.model_validate(
            service.require_product(repository.by_sku(session, sku))
        )


@router.get("/barcode/{barcode}")
def by_barcode(request: Request, barcode: Barcode) -> ProductResponse:
    with db_session(request) as session:
        return ProductResponse.model_validate(
            service.require_product(repository.by_barcode(session, barcode))
        )


@router.get("/{product_id}")
def get(request: Request, product_id: UUID) -> ProductResponse:
    with db_session(request) as session:
        return ProductResponse.model_validate(service.get_product(session, product_id))


@router.patch("/{product_id}")
def update(request: Request, product_id: UUID, data: ProductUpdate) -> ProductResponse:
    with db_session(request) as session:
        return service.update_product(session, product_id, data)


@router.post("/{product_id}/deactivate")
def deactivate(request: Request, product_id: UUID) -> ProductResponse:
    return update(request, product_id, ProductUpdate(is_active=False))


@router.post("/{product_id}/activate")
def activate(request: Request, product_id: UUID) -> ProductResponse:
    return update(request, product_id, ProductUpdate(is_active=True))
