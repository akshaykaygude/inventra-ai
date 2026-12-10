"""Admin physical stock reports and allocation preview."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.batches import reference_date
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import inventory_report as repository
from inventra_ai.schemas.inventory import (
    AllocationPreviewResponse,
    ExpiryExposureResponse,
    InventoryBalanceResponse,
    InventoryFilters,
    InventorySummaryResponse,
    LowStockFilters,
    LowStockResponse,
    PaginatedInventoryResponse,
)
from inventra_ai.schemas.product_batch import BatchPage
from inventra_ai.schemas.stock_transaction import AllocationPreviewRequest
from inventra_ai.services.catalog import CatalogNotFound, CatalogValidationError
from inventra_ai.services.inventory_allocation import preview
from inventra_ai.services.product import get_product
from inventra_ai.services.product_batch import get_batch
from inventra_ai.services.warehouse import get_warehouse

router = APIRouter(
    prefix="/inventory",
    tags=["inventory"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)


def page_values(filters: BatchPage, total: int) -> dict[str, int]:
    return {
        "total": total,
        "page": filters.page,
        "page_size": filters.page_size,
        "total_pages": (total + filters.page_size - 1) // filters.page_size,
    }


def _list(request, session, filters: InventoryFilters) -> PaginatedInventoryResponse:
    as_of = reference_date(request)
    items, total = repository.list_balances(session, as_of, filters)
    return PaginatedInventoryResponse(
        as_of_date=as_of, items=items, **page_values(filters, total)
    )


@router.get("/balances")
def list_balances(
    request: Request,
    filters: Annotated[InventoryFilters, Query()],
) -> PaginatedInventoryResponse:
    with db_session(request) as session:
        return _list(request, session, filters)


@router.get("/balances/{balance_id}")
def get_balance(request: Request, balance_id: UUID) -> InventoryBalanceResponse:
    with db_session(request) as session:
        record = repository.balance(session, balance_id, reference_date(request))
        if record is None:
            raise CatalogNotFound("Inventory balance not found")
        return InventoryBalanceResponse.model_validate(record)


@router.get("/products/{product_id}")
def products(
    request: Request,
    product_id: UUID,
    filters: Annotated[InventoryFilters, Query()],
) -> PaginatedInventoryResponse:
    with db_session(request) as session:
        get_product(session, product_id)
        if filters.product_id not in (None, product_id):
            raise CatalogValidationError("Filter conflicts with the requested parent")
        return _list(
            request, session, filters.model_copy(update={"product_id": product_id})
        )


@router.get("/warehouses/{warehouse_id}")
def warehouses(
    request: Request,
    warehouse_id: UUID,
    filters: Annotated[InventoryFilters, Query()],
) -> PaginatedInventoryResponse:
    with db_session(request) as session:
        get_warehouse(session, warehouse_id)
        if filters.warehouse_id not in (None, warehouse_id):
            raise CatalogValidationError("Filter conflicts with the requested parent")
        return _list(
            request, session, filters.model_copy(update={"warehouse_id": warehouse_id})
        )


@router.get("/batches/{batch_id}")
def batches(
    request: Request,
    batch_id: UUID,
    filters: Annotated[InventoryFilters, Query()],
) -> PaginatedInventoryResponse:
    with db_session(request) as session:
        get_batch(session, batch_id)
        if filters.batch_id not in (None, batch_id):
            raise CatalogValidationError("Filter conflicts with the requested parent")
        return _list(
            request, session, filters.model_copy(update={"batch_id": batch_id})
        )


@router.get("/summary")
def summary(
    request: Request,
    filters: Annotated[InventoryFilters, Query()],
) -> InventorySummaryResponse:
    as_of = reference_date(request)
    with db_session(request) as session:
        items, total = repository.summary(session, as_of, filters)
        return InventorySummaryResponse(
            as_of_date=as_of, items=items, **page_values(filters, total)
        )


@router.get("/low-stock")
def low_stock(
    request: Request,
    filters: Annotated[LowStockFilters, Query()],
) -> LowStockResponse:
    as_of = reference_date(request)
    with db_session(request) as session:
        items, total = repository.low_stock(session, as_of, filters)
        return LowStockResponse(
            as_of_date=as_of, items=items, **page_values(filters, total)
        )


@router.get("/expiry-exposure")
def expiry_exposure(
    request: Request,
    filters: Annotated[InventoryFilters, Query()],
) -> ExpiryExposureResponse:
    as_of = reference_date(request)
    with db_session(request) as session:
        items, total = repository.expiry_exposure(session, as_of, filters)
        return ExpiryExposureResponse(
            as_of_date=as_of, items=items, **page_values(filters, total)
        )


@router.post("/allocation-preview")
def allocation_preview(
    request: Request, data: AllocationPreviewRequest
) -> AllocationPreviewResponse:
    with db_session(request) as session:
        return preview(session, data, reference_date(request))
