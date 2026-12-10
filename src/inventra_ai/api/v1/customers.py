"""Admin customer master routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.inventory import page_values
from inventra_ai.api.v1.order_common import OrderRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import customer as repository
from inventra_ai.schemas.customer import (
    CustomerCreate,
    CustomerFilters,
    CustomerResponse,
    CustomerUpdate,
    PaginatedCustomers,
)
from inventra_ai.schemas.supplier import SupplierCode
from inventra_ai.services import customer as service

router = APIRouter(
    prefix="/customers",
    tags=["customers"],
    route_class=OrderRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("", status_code=201)
def create(request: Request, data: CustomerCreate) -> CustomerResponse:
    with db_session(request) as session:
        return service.create_customer(session, data)


@router.get("")
def list_customers(
    request: Request, filters: Annotated[CustomerFilters, Query()]
) -> PaginatedCustomers:
    with db_session(request) as session:
        items, total = repository.list_customers(session, filters)
        return PaginatedCustomers(
            items=[CustomerResponse.model_validate(item) for item in items],
            **page_values(filters, total),
        )


@router.get("/code/{code}")
def by_code(request: Request, code: SupplierCode) -> CustomerResponse:
    with db_session(request) as session:
        return CustomerResponse.model_validate(
            service.require_customer(repository.by_code(session, code))
        )


@router.get("/{customer_id}")
def get(request: Request, customer_id: UUID) -> CustomerResponse:
    with db_session(request) as session:
        return CustomerResponse.model_validate(
            service.get_customer(session, customer_id)
        )


@router.patch("/{customer_id}")
def patch(
    request: Request, customer_id: UUID, data: CustomerUpdate
) -> CustomerResponse:
    with db_session(request) as session:
        return service.update_customer(session, customer_id, data)


@router.post("/{customer_id}/activate")
def activate(request: Request, customer_id: UUID) -> CustomerResponse:
    return patch(request, customer_id, CustomerUpdate(is_active=True))


@router.post("/{customer_id}/deactivate")
def deactivate(request: Request, customer_id: UUID) -> CustomerResponse:
    return patch(request, customer_id, CustomerUpdate(is_active=False))
