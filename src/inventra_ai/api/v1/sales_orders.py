"""Admin sales orders and posting routes."""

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
from inventra_ai.repositories.orders import SALES
from inventra_ai.schemas.orders import OrderAction
from inventra_ai.schemas.sales_dispatch import (
    PaginatedSalesDispatch,
    SalesDispatchCreate,
    SalesDispatchFilters,
    SalesDispatchResponse,
)
from inventra_ai.schemas.sales_order import (
    PaginatedSalesOrderEvents,
    PaginatedSalesOrders,
    SalesOrderCreate,
    SalesOrderEventResponse,
    SalesOrderFilters,
    SalesOrderItemCreate,
    SalesOrderItemResponse,
    SalesOrderItemUpdate,
    SalesOrderResponse,
    SalesOrderUpdate,
)
from inventra_ai.services import orders as service
from inventra_ai.services.order_posting import (
    post_order,
    posting_response,
    require_posting,
)

router = APIRouter(
    tags=["sales-orders"],
    route_class=OrderRoute,
    dependencies=[Depends(require_active_admin)],
)


@router.post("/sales-orders", status_code=201)
def create(
    request: Request, data: SalesOrderCreate, admin: ActiveAdmin
) -> SalesOrderResponse:
    with db_session(request) as session:
        return service.create_order(session, SALES, data, admin.id)


@router.get("/sales-orders")
def list_orders(
    request: Request, filters: Annotated[SalesOrderFilters, Query()]
) -> PaginatedSalesOrders:
    with db_session(request) as session:
        items, total = repository.list_orders(session, SALES, filters)
        return PaginatedSalesOrders(
            items=[service.order_response(SALES, item) for item in items],
            **page_values(filters, total),
        )


@router.get("/sales-orders/{order_id}")
def get(request: Request, order_id: UUID) -> SalesOrderResponse:
    with db_session(request) as session:
        return service.order_response(
            SALES, service.get_order(session, SALES, order_id)
        )


@router.patch("/sales-orders/{order_id}")
def patch(
    request: Request, order_id: UUID, data: SalesOrderUpdate
) -> SalesOrderResponse:
    with db_session(request) as session:
        return service.update_order(session, SALES, order_id, data)


@router.post("/sales-orders/{order_id}/items", status_code=201)
def add_item(
    request: Request, order_id: UUID, data: SalesOrderItemCreate
) -> SalesOrderItemResponse:
    with db_session(request) as session:
        return service.add_item(session, SALES, order_id, data)


@router.patch("/sales-orders/{order_id}/items/{item_id}")
def update_item(
    request: Request,
    order_id: UUID,
    item_id: UUID,
    data: SalesOrderItemUpdate,
) -> SalesOrderItemResponse:
    with db_session(request) as session:
        return service.update_item(session, SALES, order_id, item_id, data)


@router.delete("/sales-orders/{order_id}/items/{item_id}", status_code=204)
def remove_item(request: Request, order_id: UUID, item_id: UUID) -> Response:
    with db_session(request) as session:
        service.remove_item(session, SALES, order_id, item_id)
    return Response(status_code=204)


def _transition(request, order_id, data, admin, action):
    with db_session(request) as session:
        return service.transition_order(
            session,
            SALES,
            order_id,
            admin.id,
            action,
            data.reason,
            reference_date(request),
        )


@router.post("/sales-orders/{order_id}/confirm")
def confirm(
    request: Request,
    order_id: UUID,
    data: OrderAction,
    admin: ActiveAdmin,
) -> SalesOrderResponse:
    return _transition(request, order_id, data, admin, "confirm")


@router.post("/sales-orders/{order_id}/cancel")
def cancel(
    request: Request,
    order_id: UUID,
    data: OrderAction,
    admin: ActiveAdmin,
) -> SalesOrderResponse:
    return _transition(request, order_id, data, admin, "cancel")


@router.post("/sales-orders/{order_id}/close")
def close(
    request: Request,
    order_id: UUID,
    data: OrderAction,
    admin: ActiveAdmin,
) -> SalesOrderResponse:
    return _transition(request, order_id, data, admin, "close")


@router.get("/sales-orders/{order_id}/events")
def events(
    request: Request,
    order_id: UUID,
    filters: Annotated[EventFilters, Query()],
) -> PaginatedSalesOrderEvents:
    with db_session(request) as session:
        service.get_order(session, SALES, order_id)
        items, total = repository.list_events(session, SALES, order_id, filters)
        return PaginatedSalesOrderEvents(
            items=[SalesOrderEventResponse.model_validate(item) for item in items],
            **page_values(filters, total),
        )


@router.post(
    "/sales-orders/{order_id}/dispatches",
    status_code=201,
    responses={200: {"description": "Successful replay"}},
)
def post_document(
    request: Request,
    response: Response,
    order_id: UUID,
    data: SalesDispatchCreate,
    admin: ActiveAdmin,
    key: StockKey,
) -> SalesDispatchResponse:
    with db_session(request) as session:
        record, created = post_order(
            session,
            SALES,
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
            service.get_order(session, SALES, order_id)
        items, total = repository.list_postings(session, SALES, filters, order_id)
        return PaginatedSalesDispatch(
            items=[posting_response(SALES, item) for item in items],
            **page_values(filters, total),
        )


@router.get("/sales-orders/{order_id}/dispatches")
def list_for_order(
    request: Request,
    order_id: UUID,
    filters: Annotated[SalesDispatchFilters, Query()],
) -> PaginatedSalesDispatch:
    return _list_posted(request, filters, order_id)


@router.get("/sales-dispatches")
def list_posted(
    request: Request, filters: Annotated[SalesDispatchFilters, Query()]
) -> PaginatedSalesDispatch:
    return _list_posted(request, filters)


@router.get("/sales-dispatches/{dispatch_id}")
def get_posted(request: Request, dispatch_id: UUID) -> SalesDispatchResponse:
    with db_session(request) as session:
        return posting_response(SALES, require_posting(session, SALES, dispatch_id))
