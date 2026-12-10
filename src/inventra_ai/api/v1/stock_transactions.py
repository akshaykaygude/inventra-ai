"""Admin stock posting and immutable history APIs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.batches import ActiveAdmin, reference_date
from inventra_ai.api.v1.catalog import CatalogRoute
from inventra_ai.api.v1.inventory import page_values
from inventra_ai.db.session import db_session
from inventra_ai.models.stock_movement import MovementDirection
from inventra_ai.models.stock_transaction import StockType
from inventra_ai.repositories import stock_movement, stock_transaction
from inventra_ai.schemas.stock_transaction import (
    IdempotencyKey,
    MovementFilters,
    PaginatedStockMovements,
    PaginatedStockTransactions,
    StockAdjustmentRequest,
    StockInRequest,
    StockMovementResponse,
    StockOutRequest,
    StockRequest,
    StockTransactionResponse,
    StockTransferRequest,
    TransactionFilters,
)
from inventra_ai.services.stock_transaction import post, require_transaction

router = APIRouter(
    tags=["stock transactions"],
    route_class=CatalogRoute,
    dependencies=[Depends(require_active_admin)],
)
StockKey = Annotated[IdempotencyKey, Header(alias="Idempotency-Key")]


def _post(
    request: Request,
    response: Response,
    data: StockRequest,
    admin: ActiveAdmin,
    key: str,
    kind: StockType,
) -> StockTransactionResponse:
    with db_session(request) as session:
        record, created = post(
            session, admin.id, kind, key, data, reference_date(request)
        )
    if not created:
        response.status_code = 200
    return record


@router.post(
    "/stock-transactions/in",
    status_code=201,
    responses={200: {"description": "Successful replay"}},
)
def post_in(
    request: Request,
    response: Response,
    data: StockInRequest,
    admin: ActiveAdmin,
    key: StockKey,
) -> StockTransactionResponse:
    kind = StockType.STOCK_IN
    return _post(request, response, data, admin, key, kind)


@router.post(
    "/stock-transactions/out",
    status_code=201,
    responses={200: {"description": "Successful replay"}},
)
def post_out(
    request: Request,
    response: Response,
    data: StockOutRequest,
    admin: ActiveAdmin,
    key: StockKey,
) -> StockTransactionResponse:
    kind = StockType.STOCK_OUT
    return _post(request, response, data, admin, key, kind)


@router.post(
    "/stock-transactions/transfer",
    status_code=201,
    responses={200: {"description": "Successful replay"}},
)
def post_transfer(
    request: Request,
    response: Response,
    data: StockTransferRequest,
    admin: ActiveAdmin,
    key: StockKey,
) -> StockTransactionResponse:
    kind = StockType.TRANSFER
    return _post(request, response, data, admin, key, kind)


@router.post(
    "/stock-transactions/adjustment",
    status_code=201,
    responses={200: {"description": "Successful replay"}},
)
def post_adjustment(
    request: Request,
    response: Response,
    data: StockAdjustmentRequest,
    admin: ActiveAdmin,
    key: StockKey,
) -> StockTransactionResponse:
    kind = (
        StockType.ADJUSTMENT_IN
        if data.direction == MovementDirection.IN
        else StockType.ADJUSTMENT_OUT
    )
    return _post(request, response, data, admin, key, kind)


@router.get("/stock-transactions")
def list_transactions(
    request: Request,
    filters: Annotated[TransactionFilters, Query()],
) -> PaginatedStockTransactions:
    with db_session(request) as session:
        items, total = stock_transaction.list_records(session, filters)
        return PaginatedStockTransactions(
            items=[StockTransactionResponse.model_validate(item) for item in items],
            **page_values(filters, total),
        )


@router.get("/stock-transactions/{transaction_id}")
def get_transaction(request: Request, transaction_id: UUID) -> StockTransactionResponse:
    with db_session(request) as session:
        return StockTransactionResponse.model_validate(
            require_transaction(session, transaction_id)
        )


def _list_movements(request: Request, filters: MovementFilters, transaction_id=None):
    with db_session(request) as session:
        if transaction_id is not None:
            require_transaction(session, transaction_id)
        items, total = stock_movement.list_records(session, filters, transaction_id)
        return PaginatedStockMovements(
            items=[StockMovementResponse.model_validate(item) for item in items],
            **page_values(filters, total),
        )


@router.get("/stock-transactions/{transaction_id}/movements")
def transaction_movements(
    request: Request,
    transaction_id: UUID,
    filters: Annotated[MovementFilters, Query()],
) -> PaginatedStockMovements:
    return _list_movements(request, filters, transaction_id)


@router.get("/stock-movements")
def list_movements(
    request: Request,
    filters: Annotated[MovementFilters, Query()],
) -> PaginatedStockMovements:
    return _list_movements(request, filters)
