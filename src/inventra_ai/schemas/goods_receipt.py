"""GoodsReceipt request and immutable response schemas."""

from datetime import date, datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from inventra_ai.schemas.catalog import CatalogInput, Description, PageMetadata
from inventra_ai.schemas.inventory import PositiveQuantity, Quantity
from inventra_ai.schemas.orders import PostingFilters
from inventra_ai.schemas.product_batch import ProductBatchCreate
from inventra_ai.schemas.supplier import Text100


class GoodsReceiptLine(CatalogInput):
    purchase_order_item_id: UUID
    received_quantity: PositiveQuantity
    storage_bin_id: UUID
    batch_id: UUID | None = None
    new_batch: ProductBatchCreate | None = None

    @model_validator(mode="after")
    def one_batch_source(self) -> Self:
        if self.batch_id is not None and self.new_batch is not None:
            raise ValueError("Supply either an existing batch or a new batch")
        return self


class GoodsReceiptCreate(CatalogInput):
    notes: Description | None = None
    supplier_delivery_reference: Text100 | None = None
    items: list[GoodsReceiptLine] = Field(min_length=1, max_length=100)


class GoodsReceiptItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    purchase_order_item_id: UUID
    product_id: UUID
    received_quantity: Quantity
    batch_id: UUID | None
    storage_bin_id: UUID
    stock_transaction_id: UUID
    created_at: datetime


class GoodsReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    receipt_number: str
    purchase_order_id: UUID
    received_by_admin_id: UUID
    supplier_delivery_reference: str | None
    notes: str | None
    posted_on: date
    created_at: datetime
    items: list[GoodsReceiptItemResponse]


class GoodsReceiptFilters(PostingFilters):
    purchase_order_id: UUID | None = None


class PaginatedGoodsReceipt(PageMetadata):
    items: list[GoodsReceiptResponse]
