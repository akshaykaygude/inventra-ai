"""Admin batch master data and history routes."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import db_session
from inventra_ai.models import Admin
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.repositories import batch_lifecycle_event, product_batch
from inventra_ai.schemas.batch_lifecycle_event import (
    BatchEventFilters,
    BatchLifecycleEventResponse,
    PaginatedBatchLifecycleEventResponse,
)
from inventra_ai.schemas.product_batch import (
    BatchExpiryCorrection,
    BatchFilters,
    BatchLifecycleTransition,
    BatchNumber,
    BatchReference,
    PaginatedProductBatchResponse,
    ProductBatchCreate,
    ProductBatchResponse,
    ProductBatchUpdate,
)
from inventra_ai.services import product_batch as service
from inventra_ai.services.expiry import business_date
from inventra_ai.services.product import get_product

router = APIRouter(
    tags=["batches"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)
ActiveAdmin = Annotated[Admin, Depends(require_active_admin)]


def reference_date(request: Request, as_of_date: date | None = None) -> date:
    return as_of_date or business_date(request.app.state.settings.business_timezone)


@router.post("/products/{product_id}/batches", status_code=201)
def create(
    request: Request,
    product_id: UUID,
    data: ProductBatchCreate,
    admin: ActiveAdmin,
) -> ProductBatchResponse:
    with db_session(request) as session:
        return service.create_batch(
            session, product_id, admin.id, data, reference_date(request)
        )


@router.get("/products/{product_id}/batches")
def list_for_product(
    request: Request,
    product_id: UUID,
    filters: Annotated[BatchFilters, Query()],
) -> PaginatedProductBatchResponse:
    with db_session(request) as session:
        return service.list_batches(
            session,
            reference_date(request, filters.as_of_date),
            filters,
            product_id=product_id,
        )


@router.get("/batches")
def list_all(
    request: Request,
    filters: Annotated[BatchFilters, Query()],
) -> PaginatedProductBatchResponse:
    with db_session(request) as session:
        return service.list_batches(
            session, reference_date(request, filters.as_of_date), filters
        )


@router.get("/products/{product_id}/batches/number/{batch_number:path}")
def by_number(
    request: Request,
    product_id: UUID,
    batch_number: BatchNumber,
    reference: Annotated[BatchReference, Query()],
) -> ProductBatchResponse:
    with db_session(request) as session:
        get_product(session, product_id)
        batch = service.require_batch(
            product_batch.by_number(session, product_id, batch_number)
        )
        return service.batch_response(
            session, batch, reference_date(request, reference.as_of_date)
        )


@router.get("/batches/{batch_id}")
def get(
    request: Request,
    batch_id: UUID,
    reference: Annotated[BatchReference, Query()],
) -> ProductBatchResponse:
    with db_session(request) as session:
        return service.batch_response(
            session,
            service.get_batch(session, batch_id),
            reference_date(request, reference.as_of_date),
        )


@router.patch("/batches/{batch_id}")
def update(
    request: Request,
    batch_id: UUID,
    data: ProductBatchUpdate,
) -> ProductBatchResponse:
    with db_session(request) as session:
        return service.update_batch(session, batch_id, data, reference_date(request))


@router.post("/batches/{batch_id}/quarantine")
def quarantine(
    request: Request,
    batch_id: UUID,
    data: BatchLifecycleTransition,
    admin: ActiveAdmin,
) -> ProductBatchResponse:
    with db_session(request) as session:
        return service.transition_batch(
            session,
            batch_id,
            admin.id,
            BatchStatus.QUARANTINED,
            data.reason,
            reference_date(request),
        )


@router.post("/batches/{batch_id}/release")
def release(
    request: Request,
    batch_id: UUID,
    data: BatchLifecycleTransition,
    admin: ActiveAdmin,
) -> ProductBatchResponse:
    with db_session(request) as session:
        return service.transition_batch(
            session,
            batch_id,
            admin.id,
            BatchStatus.ACTIVE,
            data.reason,
            reference_date(request),
        )


@router.post("/batches/{batch_id}/recall")
def recall(
    request: Request,
    batch_id: UUID,
    data: BatchLifecycleTransition,
    admin: ActiveAdmin,
) -> ProductBatchResponse:
    with db_session(request) as session:
        return service.transition_batch(
            session,
            batch_id,
            admin.id,
            BatchStatus.RECALLED,
            data.reason,
            reference_date(request),
        )


@router.post("/batches/{batch_id}/archive")
def archive(
    request: Request,
    batch_id: UUID,
    data: BatchLifecycleTransition,
    admin: ActiveAdmin,
) -> ProductBatchResponse:
    with db_session(request) as session:
        return service.transition_batch(
            session,
            batch_id,
            admin.id,
            BatchStatus.ARCHIVED,
            data.reason,
            reference_date(request),
        )


@router.post("/batches/{batch_id}/correct-expiry")
def correct_expiry(
    request: Request,
    batch_id: UUID,
    data: BatchExpiryCorrection,
    admin: ActiveAdmin,
) -> ProductBatchResponse:
    with db_session(request) as session:
        return service.correct_expiry(
            session, batch_id, admin.id, data, reference_date(request)
        )


@router.get("/batches/{batch_id}/events")
def list_events(
    request: Request,
    batch_id: UUID,
    filters: Annotated[BatchEventFilters, Query()],
) -> PaginatedBatchLifecycleEventResponse:
    with db_session(request) as session:
        service.get_batch(session, batch_id)
        events, total = batch_lifecycle_event.list_events(session, batch_id, filters)
        return PaginatedBatchLifecycleEventResponse(
            total=total,
            page=filters.page,
            page_size=filters.page_size,
            total_pages=(total + filters.page_size - 1) // filters.page_size,
            items=[
                BatchLifecycleEventResponse.model_validate(event) for event in events
            ],
        )
