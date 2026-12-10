"""Admin-only supplier endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import supplier as repository
from inventra_ai.schemas.supplier import (
    PaginatedSupplierResponse,
    SupplierCode,
    SupplierCreate,
    SupplierFilters,
    SupplierResponse,
    SupplierUpdate,
)
from inventra_ai.services import supplier as service

router = APIRouter(
    tags=["suppliers"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("/suppliers", status_code=201)
def create(request: Request, data: SupplierCreate) -> SupplierResponse:
    with db_session(request) as session:
        return service.create_supplier(session, data)


@router.get("/suppliers")
def list_all(
    request: Request, filters: Annotated[SupplierFilters, Query()]
) -> PaginatedSupplierResponse:
    with db_session(request) as session:
        records, total = repository.list_records(session, filters)
        return PaginatedSupplierResponse(
            items=[SupplierResponse.model_validate(record) for record in records],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
            total_pages=(total + filters.page_size - 1) // filters.page_size,
        )


@router.get("/suppliers/code/{code}")
def by_code(request: Request, code: SupplierCode) -> SupplierResponse:
    with db_session(request) as session:
        return SupplierResponse.model_validate(
            service.require_supplier(repository.by_code(session, code))
        )


@router.get("/suppliers/{supplier_id}")
def get(request: Request, supplier_id: UUID) -> SupplierResponse:
    with db_session(request) as session:
        return SupplierResponse.model_validate(
            service.get_supplier(session, supplier_id)
        )


@router.patch("/suppliers/{supplier_id}")
def update(
    request: Request, supplier_id: UUID, data: SupplierUpdate
) -> SupplierResponse:
    with db_session(request) as session:
        return service.update_supplier(session, supplier_id, data)


@router.post("/suppliers/{supplier_id}/activate")
def activate(request: Request, supplier_id: UUID) -> SupplierResponse:
    return update(request, supplier_id, SupplierUpdate(is_active=True))


@router.post("/suppliers/{supplier_id}/deactivate")
def deactivate(request: Request, supplier_id: UUID) -> SupplierResponse:
    return update(request, supplier_id, SupplierUpdate(is_active=False))
