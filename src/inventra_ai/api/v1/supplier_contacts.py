"""Admin-only supplier-contacts endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import supplier_contact as repository
from inventra_ai.schemas.supplier_contact import (
    PaginatedSupplierContactResponse,
    SupplierContactCreate,
    SupplierContactFilters,
    SupplierContactResponse,
    SupplierContactUpdate,
)
from inventra_ai.services import supplier_contact as service
from inventra_ai.services.supplier import get_supplier

router = APIRouter(
    tags=["supplier-contacts"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("/suppliers/{supplier_id}/contacts", status_code=201)
def create(
    request: Request, supplier_id: UUID, data: SupplierContactCreate
) -> SupplierContactResponse:
    with db_session(request) as session:
        return service.create_contact(session, supplier_id, data)


@router.get("/suppliers/{supplier_id}/contacts")
def list_all(
    request: Request,
    supplier_id: UUID,
    filters: Annotated[SupplierContactFilters, Query()],
) -> PaginatedSupplierContactResponse:
    with db_session(request) as session:
        get_supplier(session, supplier_id)
        records, total = repository.list_records(session, supplier_id, filters)
        return PaginatedSupplierContactResponse(
            items=[
                SupplierContactResponse.model_validate(record) for record in records
            ],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
            total_pages=(total + filters.page_size - 1) // filters.page_size,
        )


@router.get("/supplier-contacts/{contact_id}")
def get(request: Request, contact_id: UUID) -> SupplierContactResponse:
    with db_session(request) as session:
        return SupplierContactResponse.model_validate(
            service.get_contact(session, contact_id)
        )


@router.patch("/supplier-contacts/{contact_id}")
def update(
    request: Request, contact_id: UUID, data: SupplierContactUpdate
) -> SupplierContactResponse:
    with db_session(request) as session:
        return service.update_contact(session, contact_id, data)


@router.post("/supplier-contacts/{contact_id}/activate")
def activate(request: Request, contact_id: UUID) -> SupplierContactResponse:
    return update(request, contact_id, SupplierContactUpdate(is_active=True))


@router.post("/supplier-contacts/{contact_id}/deactivate")
def deactivate(request: Request, contact_id: UUID) -> SupplierContactResponse:
    return update(request, contact_id, SupplierContactUpdate(is_active=False))


@router.post("/supplier-contacts/{contact_id}/set-primary")
def set_primary(request: Request, contact_id: UUID) -> SupplierContactResponse:
    return update(request, contact_id, SupplierContactUpdate(is_primary=True))
