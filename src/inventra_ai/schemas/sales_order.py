"""Sales order and lifecycle API contracts."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, computed_field

from inventra_ai.models.sales_order import SalesStatus
from inventra_ai.schemas.catalog import Currency, PageMetadata, Price, Unit
from inventra_ai.schemas.inventory import PositiveQuantity, Quantity
from inventra_ai.schemas.orders import (
    ItemUpdate,
    Money,
    OrderEventFields,
    OrderFields,
    OrderSearch,
    OrderUpdate,
    line_value,
)
from inventra_ai.schemas.product_batch import CalendarDate


class SalesOrderUpdate(OrderUpdate):
    expected_dispatch_date: CalendarDate | None = None


class SalesOrderCreate(SalesOrderUpdate):
    customer_id: UUID
    warehouse_id: UUID
    order_date: CalendarDate
    currency: Currency = "INR"


class SalesOrderItemUpdate(ItemUpdate):
    unit_selling_price: Price | None = None


class SalesOrderItemCreate(SalesOrderItemUpdate):
    product_id: UUID
    ordered_quantity: PositiveQuantity


class SalesOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    sales_order_id: UUID
    product_id: UUID
    ordered_quantity: Quantity
    fulfilled_quantity: Quantity
    unit_selling_price: Money
    unit_of_measure: Unit
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def line_total(self) -> Money:
        return line_value(self.unit_selling_price, self.ordered_quantity)


class SalesOrderResponse(OrderFields):
    customer_id: UUID
    expected_dispatch_date: date | None
    status: SalesStatus
    items: list[SalesOrderItemResponse]

    @computed_field
    @property
    def order_total(self) -> Money:
        return sum((item.line_total for item in self.items), start=Decimal("0"))

    @computed_field
    @property
    def gross_fulfilled_value(self) -> Money:
        return sum(
            (
                line_value(item.unit_selling_price, item.fulfilled_quantity)
                for item in self.items
            ),
            start=Decimal("0"),
        )


class SalesOrderFilters(OrderSearch):
    customer_id: UUID | None = None
    status: SalesStatus | None = None


class SalesOrderEventResponse(OrderEventFields):
    previous_status: SalesStatus | None
    new_status: SalesStatus


class PaginatedSalesOrders(PageMetadata):
    items: list[SalesOrderResponse]


class PaginatedSalesOrderEvents(PageMetadata):
    items: list[SalesOrderEventResponse]
