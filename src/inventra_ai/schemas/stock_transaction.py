"""Stock command inputs and immutable transaction views."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    StringConstraints,
    model_validator,
)

from inventra_ai.models.stock_movement import MovementDirection
from inventra_ai.models.stock_transaction import StockType
from inventra_ai.schemas.catalog import CatalogInput, PageMetadata, Search, clean_text
from inventra_ai.schemas.inventory import PositiveQuantity, Quantity
from inventra_ai.schemas.product_batch import BatchPage, Reason
from inventra_ai.schemas.supplier import Text100, text_length

IdempotencyKey = Annotated[
    str, StringConstraints(min_length=1, max_length=128, pattern=r"^[!-~]+$")
]
ReferenceType = Annotated[str, text_length(50), AfterValidator(clean_text)]


class StockRequest(CatalogInput):
    product_id: UUID
    batch_id: UUID | None = None
    quantity: PositiveQuantity
    reason: Reason
    reference_type: ReferenceType | None = None
    reference_number: Text100 | None = None


class StockInRequest(StockRequest):
    storage_bin_id: UUID
    controlled_quarantine: bool = False


class StockOutRequest(StockRequest):
    storage_bin_id: UUID | None = None
    warehouse_id: UUID | None = None

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        if (self.storage_bin_id is None) == (self.warehouse_id is None):
            raise ValueError("Supply either a storage bin or a warehouse")
        if self.warehouse_id is not None and self.batch_id is not None:
            raise ValueError("Select a storage bin to specify an explicit batch")
        return self


class StockTransferRequest(StockRequest):
    source_bin_id: UUID
    destination_bin_id: UUID
    controlled_relocation: bool = False

    @model_validator(mode="after")
    def validate_distinct_bins(self) -> Self:
        if self.source_bin_id == self.destination_bin_id:
            raise ValueError("Source and destination bins must differ")
        return self


class StockAdjustmentRequest(StockRequest):
    storage_bin_id: UUID
    direction: MovementDirection


class AllocationPreviewRequest(CatalogInput):
    product_id: UUID
    warehouse_id: UUID
    quantity: PositiveQuantity


class StockMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    transaction_id: UUID
    position: int
    inventory_balance_id: UUID
    product_id: UUID
    batch_id: UUID | None
    storage_bin_id: UUID
    movement_direction: MovementDirection
    quantity: Quantity
    quantity_before: Quantity
    quantity_after: Quantity
    created_at: datetime


class StockTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    transaction_number: str
    transaction_type: StockType
    reference_type: str | None
    reference_number: str | None
    reason: str
    performed_by_admin_id: UUID
    created_at: datetime


class TransactionFilters(BatchPage):
    search: Search | None = None
    transaction_type: StockType | None = None
    performed_by_admin_id: UUID | None = None
    product_id: UUID | None = None
    sort_by: Literal["created_at", "transaction_number"] = "created_at"
    sort_order: Literal["asc", "desc"] = "desc"


class MovementFilters(BatchPage):
    product_id: UUID | None = None
    batch_id: UUID | None = None
    storage_bin_id: UUID | None = None
    transaction_id: UUID | None = None
    movement_direction: MovementDirection | None = None
    sort_by: Literal["created_at", "position", "quantity"] = "created_at"


class PaginatedStockTransactions(PageMetadata):
    items: list[StockTransactionResponse]


class PaginatedStockMovements(PageMetadata):
    items: list[StockMovementResponse]
