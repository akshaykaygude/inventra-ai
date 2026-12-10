"""Purchase order and lifecycle API contracts."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, computed_field

from inventra_ai.models.purchase_order import PurchaseStatus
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


class PurchaseOrderUpdate(OrderUpdate):
    expected_delivery_date: CalendarDate | None = None


class PurchaseOrderCreate(PurchaseOrderUpdate):
    supplier_id: UUID
    warehouse_id: UUID
    order_date: CalendarDate
    currency: Currency = "INR"


class PurchaseOrderItemUpdate(ItemUpdate):
    unit_purchase_price: Price | None = None


class PurchaseOrderItemCreate(PurchaseOrderItemUpdate):
    product_id: UUID
    supplier_product_id: UUID
    ordered_quantity: PositiveQuantity


class PurchaseOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    purchase_order_id: UUID
    product_id: UUID
    supplier_product_id: UUID
    ordered_quantity: Quantity
    received_quantity: Quantity
    unit_purchase_price: Money
    unit_of_measure: Unit
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def line_total(self) -> Money:
        return line_value(self.unit_purchase_price, self.ordered_quantity)


class PurchaseOrderResponse(OrderFields):
    supplier_id: UUID
    expected_delivery_date: date | None
    status: PurchaseStatus
    items: list[PurchaseOrderItemResponse]

    @computed_field
    @property
    def order_total(self) -> Money:
        return sum((item.line_total for item in self.items), start=Decimal("0"))


class PurchaseOrderFilters(OrderSearch):
    supplier_id: UUID | None = None
    status: PurchaseStatus | None = None


class PurchaseOrderEventResponse(OrderEventFields):
    previous_status: PurchaseStatus | None
    new_status: PurchaseStatus


class PaginatedPurchaseOrders(PageMetadata):
    items: list[PurchaseOrderResponse]


class PaginatedPurchaseOrderEvents(PageMetadata):
    items: list[PurchaseOrderEventResponse]
