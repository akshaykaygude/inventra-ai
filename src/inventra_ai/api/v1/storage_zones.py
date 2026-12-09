"""Admin-only storage zones endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.locations import LocationRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import storage_zone as repository
from inventra_ai.schemas.location import page_metadata
from inventra_ai.schemas.storage_zone import (
    PaginatedStorageZoneResponse,
    StorageZoneCreate,
    StorageZoneFilters,
    StorageZoneResponse,
    StorageZoneUpdate,
)
from inventra_ai.services import storage_zone as service
from inventra_ai.services.warehouse import get_warehouse

router = APIRouter(
    tags=["storage-zones"],
    route_class=LocationRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("/warehouses/{warehouse_id}/zones", status_code=201)
def create(
    request: Request, warehouse_id: UUID, data: StorageZoneCreate
) -> StorageZoneResponse:
    with db_session(request) as session:
        return service.create_zone(session, warehouse_id, data)


@router.get("/warehouses/{warehouse_id}/zones")
def list_all(
    request: Request,
    warehouse_id: UUID,
    filters: Annotated[StorageZoneFilters, Query()],
) -> PaginatedStorageZoneResponse:
    with db_session(request) as session:
        get_warehouse(session, warehouse_id)
        items, total = repository.list_zones(session, warehouse_id, filters)
        return PaginatedStorageZoneResponse(
            items=[StorageZoneResponse.model_validate(item) for item in items],
            **page_metadata(total, filters).model_dump(),
        )


@router.get("/storage-zones/{zone_id}")
def get(request: Request, zone_id: UUID) -> StorageZoneResponse:
    with db_session(request) as session:
        return StorageZoneResponse.model_validate(service.get_zone(session, zone_id))


@router.patch("/storage-zones/{zone_id}")
def update(
    request: Request, zone_id: UUID, data: StorageZoneUpdate
) -> StorageZoneResponse:
    with db_session(request) as session:
        return service.update_zone(session, zone_id, data)


@router.post("/storage-zones/{zone_id}/activate")
def activate(request: Request, zone_id: UUID) -> StorageZoneResponse:
    return update(request, zone_id, StorageZoneUpdate(is_active=True))


@router.post("/storage-zones/{zone_id}/deactivate")
def deactivate(request: Request, zone_id: UUID) -> StorageZoneResponse:
    return update(request, zone_id, StorageZoneUpdate(is_active=False))
