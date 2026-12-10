"""Admin expiry reports, FEFO candidates and policy routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.batches import reference_date
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import db_session
from inventra_ai.schemas.expiry import (
    ExpiryPolicyResponse,
    ExpiryPolicyUpdate,
    ExpirySummaryResponse,
    FEFOFilters,
    FEFOResponse,
)
from inventra_ai.schemas.product_batch import (
    BatchCriteria,
    BatchFilters,
    ExpiryStatus,
    PaginatedProductBatchResponse,
)
from inventra_ai.services import expiry as service
from inventra_ai.services.fefo import list_candidates
from inventra_ai.services.product_batch import list_batches

router = APIRouter(
    tags=["expiry"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.get("/expiry/summary")
def summary(
    request: Request,
    filters: Annotated[BatchCriteria, Query()],
) -> ExpirySummaryResponse:
    with db_session(request) as session:
        return service.summarize(
            session, reference_date(request, filters.as_of_date), filters
        )


@router.get("/expiry/expired")
def expired(
    request: Request,
    filters: Annotated[BatchFilters, Query()],
) -> PaginatedProductBatchResponse:
    with db_session(request) as session:
        return list_batches(
            session,
            reference_date(request, filters.as_of_date),
            filters,
            status=ExpiryStatus.EXPIRED,
        )


@router.get("/expiry/critical")
def critical(
    request: Request,
    filters: Annotated[BatchFilters, Query()],
) -> PaginatedProductBatchResponse:
    with db_session(request) as session:
        return list_batches(
            session,
            reference_date(request, filters.as_of_date),
            filters,
            status=ExpiryStatus.CRITICAL,
        )


@router.get("/expiry/near-expiry")
def near_expiry(
    request: Request,
    filters: Annotated[BatchFilters, Query()],
) -> PaginatedProductBatchResponse:
    with db_session(request) as session:
        return list_batches(
            session,
            reference_date(request, filters.as_of_date),
            filters,
            status=ExpiryStatus.NEAR_EXPIRY,
        )


@router.get("/products/{product_id}/batches/fefo")
def fefo(
    request: Request,
    product_id: UUID,
    filters: Annotated[FEFOFilters, Query()],
) -> FEFOResponse:
    with db_session(request) as session:
        return list_candidates(
            session,
            product_id,
            reference_date(request, filters.as_of_date),
            filters.limit,
        )


@router.get("/expiry/policy")
def global_policy(request: Request) -> ExpiryPolicyResponse:
    with db_session(request) as session:
        return service.get_policy(session, None)


@router.put("/expiry/policy")
def put_global_policy(
    request: Request, data: ExpiryPolicyUpdate
) -> ExpiryPolicyResponse:
    with db_session(request) as session:
        return service.put_policy(session, None, data)


@router.get("/products/{product_id}/expiry-policy")
def product_policy(request: Request, product_id: UUID) -> ExpiryPolicyResponse:
    with db_session(request) as session:
        return service.get_policy(session, product_id)


@router.put("/products/{product_id}/expiry-policy")
def put_product_policy(
    request: Request,
    product_id: UUID,
    data: ExpiryPolicyUpdate,
) -> ExpiryPolicyResponse:
    with db_session(request) as session:
        return service.put_policy(session, product_id, data)


@router.delete("/products/{product_id}/expiry-policy", status_code=204)
def delete_product_policy(request: Request, product_id: UUID) -> Response:
    with db_session(request) as session:
        service.delete_policy(session, product_id)
    return Response(status_code=204)
