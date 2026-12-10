"""Quantity conventions, physical balances and inventory reporting contracts."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer

from inventra_ai.schemas.catalog import PageMetadata, Search, Unit, exact_price
from inventra_ai.schemas.product_batch import BatchPage, ExpiryStatus

MAX_QUANTITY = Decimal("999999999999999.999")
Quantity = Annotated[
    Decimal, PlainSerializer(lambda value: format(value, ".3f"), when_used="json")
]
PositiveQuantity = Annotated[
    Quantity,
    BeforeValidator(exact_price),
    Field(gt=0, max_digits=18, decimal_places=3, allow_inf_nan=False),
]
NonnegativeQuantity = Annotated[
    Quantity,
    BeforeValidator(exact_price),
    Field(ge=0, max_digits=18, decimal_places=3, allow_inf_nan=False),
]


class InventoryFilters(BatchPage):
    search: Search | None = None
    product_id: UUID | None = None
    warehouse_id: UUID | None = None
    batch_id: UUID | None = None
    storage_bin_id: UUID | None = None
    positive_only: bool = False
    eligible: bool | None = None
    sort_by: Literal["product_id", "quantity_on_hand", "updated_at"] = "product_id"


class LowStockFilters(BatchPage):
    search: Search | None = None
    product_id: UUID | None = None
    warehouse_id: UUID | None = None
    sort_by: Literal["product_id", "eligible_quantity", "reorder_point"] = "product_id"


class InventoryBalanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    batch_id: UUID | None
    storage_bin_id: UUID
    warehouse_id: UUID
    unit_of_measure: Unit
    quantity_on_hand: Quantity
    eligible_quantity: Quantity
    created_at: datetime
    updated_at: datetime


class PaginatedInventoryResponse(PageMetadata):
    as_of_date: date
    items: list[InventoryBalanceResponse]


class InventoryStockGroup(BaseModel):
    product_id: UUID
    warehouse_id: UUID
    unit_of_measure: Unit
    physical_quantity: Quantity
    eligible_quantity: Quantity


class InventorySummaryResponse(PageMetadata):
    as_of_date: date
    items: list[InventoryStockGroup]


class LowStockGroup(InventoryStockGroup):
    policy_id: UUID
    minimum_stock: Quantity
    reorder_point: Quantity
    maximum_stock: Quantity | None
    out_of_stock: bool


class LowStockResponse(PageMetadata):
    as_of_date: date
    items: list[LowStockGroup]


class ExpiryExposureGroup(InventoryStockGroup):
    batch_id: UUID | None
    expiry_status: ExpiryStatus
    blocked_quantity: Quantity


class ExpiryExposureResponse(PageMetadata):
    as_of_date: date
    items: list[ExpiryExposureGroup]


class AllocationLine(BaseModel):
    inventory_balance_id: UUID
    batch_id: UUID | None
    storage_bin_id: UUID
    origin_movement_id: UUID
    quantity: Quantity


class AllocationPreviewResponse(BaseModel):
    product_id: UUID
    as_of_date: date
    requested_quantity: Quantity
    allocated_quantity: Quantity
    sufficient: bool
    items: list[AllocationLine]
