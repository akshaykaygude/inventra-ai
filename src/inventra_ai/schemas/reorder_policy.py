"""Warehouse reorder policy inputs and output."""

from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from inventra_ai.schemas.catalog import CatalogInput, PageMetadata, Search
from inventra_ai.schemas.inventory import NonnegativeQuantity, Quantity
from inventra_ai.schemas.product_batch import BatchPage


class ReorderThresholds(CatalogInput):
    minimum_stock: NonnegativeQuantity
    reorder_point: NonnegativeQuantity
    maximum_stock: NonnegativeQuantity | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if not valid_thresholds(
            self.minimum_stock, self.reorder_point, self.maximum_stock
        ):
            raise ValueError(
                "Thresholds must satisfy minimum <= reorder point <= maximum"
            )
        return self


def valid_thresholds(
    minimum: Decimal, reorder: Decimal, maximum: Decimal | None
) -> bool:
    return minimum <= reorder and (maximum is None or reorder <= maximum)


class ReorderPolicyCreate(ReorderThresholds):
    product_id: UUID
    warehouse_id: UUID


class ReorderPolicyUpdate(CatalogInput):
    minimum_stock: NonnegativeQuantity | None = None
    reorder_point: NonnegativeQuantity | None = None
    maximum_stock: NonnegativeQuantity | None = None
    is_active: bool | None = None

    @field_validator("minimum_stock", "reorder_point", "is_active")
    @classmethod
    def reject_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class ReorderPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    warehouse_id: UUID
    minimum_stock: Quantity
    reorder_point: Quantity
    maximum_stock: Quantity | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ReorderPolicyFilters(BatchPage):
    search: Search | None = None
    product_id: UUID | None = None
    warehouse_id: UUID | None = None
    is_active: bool | None = None
    sort_by: Literal["created_at", "reorder_point", "minimum_stock"] = "created_at"


class PaginatedReorderPolicies(PageMetadata):
    items: list[ReorderPolicyResponse]
