"""Admin-only supplier-products endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import supplier_product as repository
from inventra_ai.schemas.supplier_product import (
    PaginatedSupplierProductResponse,
    SupplierProductCreate,
    SupplierProductFilters,
    SupplierProductResponse,
    SupplierProductUpdate,
)
from inventra_ai.services import supplier_product as service
from inventra_ai.services.product import get_product
from inventra_ai.services.supplier import get_supplier

router = APIRouter(
    tags=["supplier-products"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("/suppliers/{supplier_id}/products", status_code=201)
def create(
    request: Request, supplier_id: UUID, data: SupplierProductCreate
) -> SupplierProductResponse:
    with db_session(request) as session:
        return service.create_mapping(session, supplier_id, data)


@router.get("/suppliers/{supplier_id}/products")
def list_all(
    request: Request,
    supplier_id: UUID,
    filters: Annotated[SupplierProductFilters, Query()],
) -> PaginatedSupplierProductResponse:
    with db_session(request) as session:
        get_supplier(session, supplier_id)
        records, total = repository.list_records(
            session, filters, supplier_id=supplier_id
        )
        return PaginatedSupplierProductResponse(
            items=[
                SupplierProductResponse.model_validate(record) for record in records
            ],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
            total_pages=(total + filters.page_size - 1) // filters.page_size,
        )


@router.get("/products/{product_id}/suppliers")
def list_by_product(
    request: Request,
    product_id: UUID,
    filters: Annotated[SupplierProductFilters, Query()],
) -> PaginatedSupplierProductResponse:
    with db_session(request) as session:
        get_product(session, product_id)
        records, total = repository.list_records(
            session, filters, product_id=product_id
        )
        return PaginatedSupplierProductResponse(
            items=[
                SupplierProductResponse.model_validate(record) for record in records
            ],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
            total_pages=(total + filters.page_size - 1) // filters.page_size,
        )


@router.get("/supplier-products/{mapping_id}")
def get(request: Request, mapping_id: UUID) -> SupplierProductResponse:
    with db_session(request) as session:
        return SupplierProductResponse.model_validate(
            service.get_mapping(session, mapping_id)
        )


@router.patch("/supplier-products/{mapping_id}")
def update(
    request: Request, mapping_id: UUID, data: SupplierProductUpdate
) -> SupplierProductResponse:
    with db_session(request) as session:
        return service.update_mapping(session, mapping_id, data)


@router.post("/supplier-products/{mapping_id}/activate")
def activate(request: Request, mapping_id: UUID) -> SupplierProductResponse:
    return update(request, mapping_id, SupplierProductUpdate(is_active=True))


@router.post("/supplier-products/{mapping_id}/deactivate")
def deactivate(request: Request, mapping_id: UUID) -> SupplierProductResponse:
    return update(request, mapping_id, SupplierProductUpdate(is_active=False))


@router.post("/supplier-products/{mapping_id}/set-preferred")
def set_preferred(request: Request, mapping_id: UUID) -> SupplierProductResponse:
    return update(request, mapping_id, SupplierProductUpdate(is_preferred=True))
