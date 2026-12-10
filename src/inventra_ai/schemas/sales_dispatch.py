"""SalesDispatch request and immutable response schemas."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from inventra_ai.schemas.catalog import CatalogInput, Description, PageMetadata
from inventra_ai.schemas.inventory import PositiveQuantity, Quantity
from inventra_ai.schemas.orders import PostingFilters


class SalesDispatchLine(CatalogInput):
    sales_order_item_id: UUID
    dispatched_quantity: PositiveQuantity


class SalesDispatchCreate(CatalogInput):
    notes: Description | None = None
    items: list[SalesDispatchLine] = Field(min_length=1, max_length=100)


class SalesDispatchItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    sales_order_item_id: UUID
    product_id: UUID
    dispatched_quantity: Quantity
    stock_transaction_id: UUID
    created_at: datetime


class SalesDispatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    dispatch_number: str
    sales_order_id: UUID
    dispatched_by_admin_id: UUID
    notes: str | None
    posted_on: date
    created_at: datetime
    items: list[SalesDispatchItemResponse]


class SalesDispatchFilters(PostingFilters):
    sales_order_id: UUID | None = None


class PaginatedSalesDispatch(PageMetadata):
    items: list[SalesDispatchResponse]
