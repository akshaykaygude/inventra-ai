"""SupplierProduct request, response and listing schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    AliasPath,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_serializer,
    field_validator,
    model_validator,
)

from inventra_ai.schemas.catalog import (
    CatalogInput,
    Currency,
    PageFilters,
    PageMetadata,
    Price,
    clean_text,
    exact_price,
)
from inventra_ai.schemas.supplier import Days


def nonblank_sku(value: str) -> str:
    if not value.strip():
        raise ValueError("Supplier SKU must not be blank")
    return clean_text(value)


SupplierSku = Annotated[
    str, StringConstraints(max_length=100), AfterValidator(nonblank_sku)
]
Quantity = Annotated[
    Decimal,
    Field(gt=0, max_digits=14, decimal_places=3, allow_inf_nan=False),
    BeforeValidator(exact_price),
]
QueryPrice = Annotated[
    Decimal, Field(ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False)
]


class SupplierProductFields(CatalogInput):
    supplier_sku: SupplierSku | None = None
    purchase_price: Price
    currency: Currency = "INR"
    lead_time_days: Days
    minimum_order_quantity: Quantity = Decimal("1")
    is_preferred: bool = False
    is_active: bool = True


class SupplierProductCreate(SupplierProductFields):
    product_id: UUID


class SupplierProductUpdate(CatalogInput):
    supplier_sku: SupplierSku | None = None
    purchase_price: Price | None = None
    currency: Currency | None = None
    lead_time_days: Days | None = None
    minimum_order_quantity: Quantity | None = None
    is_preferred: bool | None = None
    is_active: bool | None = None

    @field_validator(
        "purchase_price",
        "currency",
        "lead_time_days",
        "minimum_order_quantity",
        "is_preferred",
        "is_active",
    )
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class SupplierProductResponse(SupplierProductFields):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
    supplier_id: UUID
    product_id: UUID
    supplier_code: str = Field(validation_alias=AliasPath("supplier", "code"))
    product_sku: str = Field(validation_alias=AliasPath("product", "sku"))

    @field_serializer("purchase_price", when_used="json")
    def serialize_price(self, value: Decimal) -> str:
        return format(value if value else Decimal(0), ".2f")

    @field_serializer("minimum_order_quantity", when_used="json")
    def serialize_quantity(self, value: Decimal) -> str:
        return format(value, ".3f")


class SupplierProductFilters(PageFilters):
    supplier_id: UUID | None = None
    product_id: UUID | None = None
    currency: Currency | None = None
    min_purchase_price: QueryPrice | None = None
    max_purchase_price: QueryPrice | None = None
    max_lead_time_days: Days | None = None
    is_preferred: bool | None = None
    sort_by: Literal[
        "purchase_price", "lead_time_days", "supplier_sku", "created_at", "updated_at"
    ] = "created_at"
    sort_order: Literal["asc", "desc"] = "asc"

    @model_validator(mode="after")
    def validate_price_range(self) -> Self:
        if (
            self.min_purchase_price is not None
            and self.max_purchase_price is not None
            and self.min_purchase_price > self.max_purchase_price
        ):
            raise ValueError("min_purchase_price must not exceed max_purchase_price")
        return self


class PaginatedSupplierProductResponse(PageMetadata):
    items: list[SupplierProductResponse]
