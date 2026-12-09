"""Admin-only warehouses endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.locations import LocationRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import warehouse as repository
from inventra_ai.schemas.location import Code, page_metadata
from inventra_ai.schemas.warehouse import (
    PaginatedWarehouseResponse,
    WarehouseCreate,
    WarehouseFilters,
    WarehouseResponse,
    WarehouseUpdate,
)
from inventra_ai.services import warehouse as service

router = APIRouter(
    tags=["warehouses"],
    route_class=LocationRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("/warehouses", status_code=201)
def create(request: Request, data: WarehouseCreate) -> WarehouseResponse:
    with db_session(request) as session:
        return service.create_warehouse(session, data)


@router.get("/warehouses")
def list_all(
    request: Request, filters: Annotated[WarehouseFilters, Query()]
) -> PaginatedWarehouseResponse:
    with db_session(request) as session:
        items, total = repository.list_warehouses(session, filters)
        return PaginatedWarehouseResponse(
            items=[WarehouseResponse.model_validate(item) for item in items],
            **page_metadata(total, filters).model_dump(),
        )


@router.get("/warehouses/code/{code}")
def by_code(request: Request, code: Code) -> WarehouseResponse:
    with db_session(request) as session:
        return WarehouseResponse.model_validate(
            service.require_warehouse(repository.by_code(session, code))
        )


@router.get("/warehouses/{warehouse_id}")
def get(request: Request, warehouse_id: UUID) -> WarehouseResponse:
    with db_session(request) as session:
        return WarehouseResponse.model_validate(
            service.get_warehouse(session, warehouse_id)
        )


@router.patch("/warehouses/{warehouse_id}")
def update(
    request: Request, warehouse_id: UUID, data: WarehouseUpdate
) -> WarehouseResponse:
    with db_session(request) as session:
        return service.update_warehouse(session, warehouse_id, data)


@router.post("/warehouses/{warehouse_id}/activate")
def activate(request: Request, warehouse_id: UUID) -> WarehouseResponse:
    return update(request, warehouse_id, WarehouseUpdate(is_active=True))


@router.post("/warehouses/{warehouse_id}/deactivate")
def deactivate(request: Request, warehouse_id: UUID) -> WarehouseResponse:
    return update(request, warehouse_id, WarehouseUpdate(is_active=False))
