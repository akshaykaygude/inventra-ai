"""Product inputs, listing filters and responses."""

from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    field_serializer,
    field_validator,
    model_validator,
)

from inventra_ai.schemas.catalog import (
    Barcode,
    Brand,
    CatalogInput,
    Currency,
    Description,
    PageFilters,
    PageMetadata,
    Price,
    ProductName,
    Sku,
    Unit,
)


class ProductCreate(CatalogInput):
    category_id: UUID
    name: ProductName
    sku: Sku
    barcode: Barcode | None = None
    description: Description | None = None
    brand: Brand | None = None
    unit_of_measure: Unit
    cost_price: Price
    selling_price: Price
    currency: Currency = "INR"
    requires_expiry_tracking: bool = False
    is_active: bool = True


class ProductUpdate(CatalogInput):
    category_id: UUID | None = None
    name: ProductName | None = None
    sku: Sku | None = None
    barcode: Barcode | None = None
    description: Description | None = None
    brand: Brand | None = None
    unit_of_measure: Unit | None = None
    cost_price: Price | None = None
    selling_price: Price | None = None
    currency: Currency | None = None
    requires_expiry_tracking: bool | None = None
    is_active: bool | None = None

    @field_validator(
        "category_id",
        "name",
        "sku",
        "unit_of_measure",
        "cost_price",
        "selling_price",
        "currency",
        "requires_expiry_tracking",
        "is_active",
    )
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class ProductFilters(PageFilters):
    category_id: UUID | None = None
    brand: Brand | None = None
    requires_expiry_tracking: bool | None = None
    min_price: Price | None = None
    max_price: Price | None = None
    sort_by: Literal[
        "name", "sku", "cost_price", "selling_price", "created_at", "updated_at"
    ] = "name"
    sort_order: Literal["asc", "desc"] = "asc"

    @model_validator(mode="after")
    def validate_price_range(self) -> Self:
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price must not exceed max_price")
        return self


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    category_id: UUID
    name: str
    sku: str
    barcode: str | None
    description: str | None
    brand: str | None
    unit_of_measure: Unit
    cost_price: Decimal
    selling_price: Decimal
    currency: Currency
    requires_expiry_tracking: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @field_serializer("cost_price", "selling_price", when_used="json")
    def serialize_price(self, value: Decimal) -> str:
        return format(value if value else Decimal(0), ".2f")


class PaginatedProductResponse(PageMetadata):
    items: list[ProductResponse]
