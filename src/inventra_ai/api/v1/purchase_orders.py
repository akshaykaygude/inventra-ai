"""Admin purchase orders and posting routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.batches import ActiveAdmin, reference_date
from inventra_ai.api.v1.inventory import page_values
from inventra_ai.api.v1.order_common import EventFilters, OrderRoute
from inventra_ai.api.v1.stock_transactions import StockKey
from inventra_ai.db.session import db_session
from inventra_ai.repositories import orders as repository
from inventra_ai.repositories.orders import PURCHASE
from inventra_ai.schemas.goods_receipt import (
    GoodsReceiptCreate,
    GoodsReceiptFilters,
    GoodsReceiptResponse,
    PaginatedGoodsReceipt,
)
from inventra_ai.schemas.orders import OrderAction
from inventra_ai.schemas.purchase_order import (
    PaginatedPurchaseOrderEvents,
    PaginatedPurchaseOrders,
    PurchaseOrderCreate,
    PurchaseOrderEventResponse,
    PurchaseOrderFilters,
    PurchaseOrderItemCreate,
    PurchaseOrderItemResponse,
    PurchaseOrderItemUpdate,
    PurchaseOrderResponse,
    PurchaseOrderUpdate,
)
from inventra_ai.services import orders as service
from inventra_ai.services.order_posting import (
    post_order,
    posting_response,
    require_posting,
)

router = APIRouter(
    tags=["purchase-orders"],
    route_class=OrderRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("/purchase-orders", status_code=201)
def create(
    request: Request, data: PurchaseOrderCreate, admin: ActiveAdmin
) -> PurchaseOrderResponse:
    with db_session(request) as session:
        return service.create_order(session, PURCHASE, data, admin.id)


@router.get("/purchase-orders")
def list_orders(
    request: Request, filters: Annotated[PurchaseOrderFilters, Query()]
) -> PaginatedPurchaseOrders:
    with db_session(request) as session:
        items, total = repository.list_orders(session, PURCHASE, filters)
        return PaginatedPurchaseOrders(
            items=[service.order_response(PURCHASE, item) for item in items],
            **page_values(filters, total),
        )


@router.get("/purchase-orders/{order_id}")
def get(request: Request, order_id: UUID) -> PurchaseOrderResponse:
    with db_session(request) as session:
        return service.order_response(
            PURCHASE, service.get_order(session, PURCHASE, order_id)
        )


@router.patch("/purchase-orders/{order_id}")
def patch(
    request: Request, order_id: UUID, data: PurchaseOrderUpdate
) -> PurchaseOrderResponse:
    with db_session(request) as session:
        return service.update_order(session, PURCHASE, order_id, data)


@router.post("/purchase-orders/{order_id}/items", status_code=201)
def add_item(
    request: Request, order_id: UUID, data: PurchaseOrderItemCreate
) -> PurchaseOrderItemResponse:
    with db_session(request) as session:
        return service.add_item(session, PURCHASE, order_id, data)


@router.patch("/purchase-orders/{order_id}/items/{item_id}")
def update_item(
    request: Request,
    order_id: UUID,
    item_id: UUID,
    data: PurchaseOrderItemUpdate,
) -> PurchaseOrderItemResponse:
    with db_session(request) as session:
        return service.update_item(session, PURCHASE, order_id, item_id, data)


@router.delete("/purchase-orders/{order_id}/items/{item_id}", status_code=204)
def remove_item(request: Request, order_id: UUID, item_id: UUID) -> Response:
    with db_session(request) as session:
        service.remove_item(session, PURCHASE, order_id, item_id)
    return Response(status_code=204)


def _transition(request, order_id, data, admin, action):
    with db_session(request) as session:
        return service.transition_order(
            session,
            PURCHASE,
            order_id,
            admin.id,
            action,
            data.reason,
            reference_date(request),
        )


@router.post("/purchase-orders/{order_id}/confirm")
def confirm(
    request: Request,
    order_id: UUID,
    data: OrderAction,
    admin: ActiveAdmin,
) -> PurchaseOrderResponse:
    return _transition(request, order_id, data, admin, "confirm")


@router.post("/purchase-orders/{order_id}/cancel")
def cancel(
    request: Request,
    order_id: UUID,
    data: OrderAction,
    admin: ActiveAdmin,
) -> PurchaseOrderResponse:
    return _transition(request, order_id, data, admin, "cancel")


@router.post("/purchase-orders/{order_id}/close")
def close(
    request: Request,
    order_id: UUID,
    data: OrderAction,
    admin: ActiveAdmin,
) -> PurchaseOrderResponse:
    return _transition(request, order_id, data, admin, "close")


@router.get("/purchase-orders/{order_id}/events")
def events(
    request: Request,
    order_id: UUID,
    filters: Annotated[EventFilters, Query()],
) -> PaginatedPurchaseOrderEvents:
    with db_session(request) as session:
        service.get_order(session, PURCHASE, order_id)
        items, total = repository.list_events(session, PURCHASE, order_id, filters)
        return PaginatedPurchaseOrderEvents(
            items=[PurchaseOrderEventResponse.model_validate(item) for item in items],
            **page_values(filters, total),
        )


@router.post(
    "/purchase-orders/{order_id}/receipts",
    status_code=201,
    responses={200: {"description": "Successful replay"}},
)
def post_document(
    request: Request,
    response: Response,
    order_id: UUID,
    data: GoodsReceiptCreate,
    admin: ActiveAdmin,
    key: StockKey,
) -> GoodsReceiptResponse:
    with db_session(request) as session:
        record, created = post_order(
            session,
            PURCHASE,
            order_id,
            admin.id,
            key,
            data,
            reference_date(request),
        )
    if not created:
        response.status_code = 200
    return record


def _list_posted(request, filters, order_id=None):
    with db_session(request) as session:
        if order_id is not None:
            service.get_order(session, PURCHASE, order_id)
        items, total = repository.list_postings(session, PURCHASE, filters, order_id)
        return PaginatedGoodsReceipt(
            items=[posting_response(PURCHASE, item) for item in items],
            **page_values(filters, total),
        )


@router.get("/purchase-orders/{order_id}/receipts")
def list_for_order(
    request: Request,
    order_id: UUID,
    filters: Annotated[GoodsReceiptFilters, Query()],
) -> PaginatedGoodsReceipt:
    return _list_posted(request, filters, order_id)


@router.get("/goods-receipts")
def list_posted(
    request: Request, filters: Annotated[GoodsReceiptFilters, Query()]
) -> PaginatedGoodsReceipt:
    return _list_posted(request, filters)


@router.get("/goods-receipts/{receipt_id}")
def get_posted(request: Request, receipt_id: UUID) -> GoodsReceiptResponse:
    with db_session(request) as session:
        return posting_response(
            PURCHASE, require_posting(session, PURCHASE, receipt_id)
        )
