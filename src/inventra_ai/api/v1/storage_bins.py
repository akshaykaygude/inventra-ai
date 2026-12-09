"""Admin-only storage bins endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.locations import LocationRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import storage_bin as repository
from inventra_ai.schemas.location import page_metadata
from inventra_ai.schemas.storage_bin import (
    PaginatedStorageBinResponse,
    StorageBinCreate,
    StorageBinFilters,
    StorageBinResponse,
    StorageBinUpdate,
)
from inventra_ai.services import storage_bin as service
from inventra_ai.services.storage_zone import get_zone

router = APIRouter(
    tags=["storage-bins"],
    route_class=LocationRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("/storage-zones/{zone_id}/bins", status_code=201)
def create(
    request: Request, zone_id: UUID, data: StorageBinCreate
) -> StorageBinResponse:
    with db_session(request) as session:
        return service.create_bin(session, zone_id, data)


@router.get("/storage-zones/{zone_id}/bins")
def list_all(
    request: Request, zone_id: UUID, filters: Annotated[StorageBinFilters, Query()]
) -> PaginatedStorageBinResponse:
    with db_session(request) as session:
        get_zone(session, zone_id)
        items, total = repository.list_bins(session, zone_id, filters)
        return PaginatedStorageBinResponse(
            items=[StorageBinResponse.model_validate(item) for item in items],
            **page_metadata(total, filters).model_dump(),
        )


@router.get("/storage-bins/{bin_id}")
def get(request: Request, bin_id: UUID) -> StorageBinResponse:
    with db_session(request) as session:
        return StorageBinResponse.model_validate(service.get_bin(session, bin_id))


@router.patch("/storage-bins/{bin_id}")
def update(
    request: Request, bin_id: UUID, data: StorageBinUpdate
) -> StorageBinResponse:
    with db_session(request) as session:
        return service.update_bin(session, bin_id, data)


@router.post("/storage-bins/{bin_id}/activate")
def activate(request: Request, bin_id: UUID) -> StorageBinResponse:
    return update(request, bin_id, StorageBinUpdate(is_active=True))


@router.post("/storage-bins/{bin_id}/deactivate")
def deactivate(request: Request, bin_id: UUID) -> StorageBinResponse:
    return update(request, bin_id, StorageBinUpdate(is_active=False))
