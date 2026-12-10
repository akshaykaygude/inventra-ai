"""Admin procurement and sales operational reports."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from inventra_ai.api.auth import require_active_admin
from inventra_ai.api.v1.inventory import page_values
from inventra_ai.api.v1.order_common import OrderRoute
from inventra_ai.db.session import db_session
from inventra_ai.repositories import order_reports, orders
from inventra_ai.repositories.orders import PURCHASE, SALES
from inventra_ai.schemas.order_reports import (
    DailyDemand,
    OrderSummary,
    ProductPerformance,
    SupplierPerformance,
)
from inventra_ai.schemas.purchase_order import (
    PaginatedPurchaseOrders,
    PurchaseOrderFilters,
)
from inventra_ai.schemas.sales_order import PaginatedSalesOrders, SalesOrderFilters
from inventra_ai.services.orders import order_response

router = APIRouter(
    prefix="/reports",
    tags=["order reports"],
    route_class=OrderRoute,
    dependencies=[Depends(require_active_admin)],
)


def _summary(request, models, filters):
    with db_session(request) as session:
        items, total = order_reports.product_performance(session, models, filters)
        return OrderSummary(
            currencies=order_reports.currency_totals(session, models, filters),
            items=items,
            **page_values(filters, total),
        )


@router.get("/procurement/summary")
def procurement_summary(
    request: Request,
    filters: Annotated[PurchaseOrderFilters, Query()],
) -> OrderSummary:
    return _summary(request, PURCHASE, filters)


@router.get("/sales/summary")
def sales_summary(
    request: Request, filters: Annotated[SalesOrderFilters, Query()]
) -> OrderSummary:
    return _summary(request, SALES, filters)


@router.get("/procurement/supplier-performance")
def supplier_performance(
    request: Request,
    filters: Annotated[PurchaseOrderFilters, Query()],
) -> SupplierPerformance:
    with db_session(request) as session:
        items, total = order_reports.supplier_performance(session, filters)
        return SupplierPerformance(items=items, **page_values(filters, total))


@router.get("/sales/product-performance")
def product_performance(
    request: Request,
    filters: Annotated[SalesOrderFilters, Query()],
) -> ProductPerformance:
    with db_session(request) as session:
        items, total = order_reports.product_performance(session, SALES, filters)
        return ProductPerformance(items=items, **page_values(filters, total))


@router.get("/sales/daily-demand")
def daily_demand(
    request: Request, filters: Annotated[SalesOrderFilters, Query()]
) -> DailyDemand:
    with db_session(request) as session:
        items, total = order_reports.daily_demand(session, filters)
        return DailyDemand(items=items, **page_values(filters, total))


@router.get("/procurement/open-orders")
def open_purchase_orders(
    request: Request,
    filters: Annotated[PurchaseOrderFilters, Query()],
) -> PaginatedPurchaseOrders:
    with db_session(request) as session:
        items, total = orders.list_orders(session, PURCHASE, filters, open_only=True)
        return PaginatedPurchaseOrders(
            items=[order_response(PURCHASE, order) for order in items],
            **page_values(filters, total),
        )


@router.get("/sales/open-orders")
def open_sales_orders(
    request: Request,
    filters: Annotated[SalesOrderFilters, Query()],
) -> PaginatedSalesOrders:
    with db_session(request) as session:
        items, total = orders.list_orders(session, SALES, filters, open_only=True)
        return PaginatedSalesOrders(
            items=[order_response(SALES, order) for order in items],
            **page_values(filters, total),
        )
