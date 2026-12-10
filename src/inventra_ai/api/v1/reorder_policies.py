"""Admin reorder policy endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.api.v1.inventory import page_values
from inventra_ai.db.session import db_session
from inventra_ai.repositories import reorder_policy as repository
from inventra_ai.schemas.reorder_policy import (
    PaginatedReorderPolicies,
    ReorderPolicyCreate,
    ReorderPolicyFilters,
    ReorderPolicyResponse,
    ReorderPolicyUpdate,
)
from inventra_ai.services import reorder_policy as service

router = APIRouter(
    prefix="/reorder-policies",
    tags=["reorder policies"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("", status_code=201)
def create(request: Request, data: ReorderPolicyCreate) -> ReorderPolicyResponse:
    with db_session(request) as session:
        return service.create_policy(session, data)


@router.get("")
def list_records(
    request: Request,
    filters: Annotated[ReorderPolicyFilters, Query()],
) -> PaginatedReorderPolicies:
    with db_session(request) as session:
        items, total = repository.list_records(session, filters)
        return PaginatedReorderPolicies(
            items=[ReorderPolicyResponse.model_validate(item) for item in items],
            **page_values(filters, total),
        )


@router.get("/{policy_id}")
def get(request: Request, policy_id: UUID) -> ReorderPolicyResponse:
    with db_session(request) as session:
        return ReorderPolicyResponse.model_validate(
            service.get_policy(session, policy_id)
        )


@router.patch("/{policy_id}")
def update(
    request: Request, policy_id: UUID, data: ReorderPolicyUpdate
) -> ReorderPolicyResponse:
    with db_session(request) as session:
        return service.update_policy(session, policy_id, data)


@router.post("/{policy_id}/activate")
def activate(request: Request, policy_id: UUID) -> ReorderPolicyResponse:
    return update(request, policy_id, ReorderPolicyUpdate(is_active=True))


@router.post("/{policy_id}/deactivate")
def deactivate(request: Request, policy_id: UUID) -> ReorderPolicyResponse:
    return update(request, policy_id, ReorderPolicyUpdate(is_active=False))
