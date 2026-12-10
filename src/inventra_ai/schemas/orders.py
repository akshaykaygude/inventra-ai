"""Shared order validation, money serialization, and list filters."""

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    PlainSerializer,
    field_validator,
    model_validator,
)

from inventra_ai.schemas.catalog import CatalogInput, Currency, Description, Search
from inventra_ai.schemas.inventory import PositiveQuantity
from inventra_ai.schemas.product_batch import BatchPage, CalendarDate, Reason

Money = Annotated[
    Decimal,
    PlainSerializer(lambda value: format(value or Decimal(0), ".2f"), when_used="json"),
]


def line_value(price: Decimal, quantity: Decimal) -> Decimal:
    return (price * quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class OrderUpdate(CatalogInput):
    order_date: CalendarDate | None = None
    currency: Currency | None = None
    notes: Description | None = None

    @field_validator("order_date", "currency")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class OrderFields(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_number: str
    warehouse_id: UUID
    order_date: date
    currency: Currency
    notes: str | None
    created_by_admin_id: UUID
    confirmed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OrderSearch(BatchPage):
    search: Search | None = None
    product_id: UUID | None = None
    warehouse_id: UUID | None = None
    currency: Currency | None = None
    date_from: CalendarDate | None = None
    date_to: CalendarDate | None = None
    sort_by: Literal["order_date", "created_at", "order_number"] = "order_date"
    sort_order: Literal["asc", "desc"] = "desc"

    @model_validator(mode="after")
    def date_range(self) -> Self:
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("Date range start must not exceed its end")
        return self


class OrderEventFields(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    order_id: UUID
    reason: str
    changed_by_admin_id: UUID
    created_at: datetime


class OrderAction(CatalogInput):
    reason: Reason


class ItemUpdate(CatalogInput):
    ordered_quantity: PositiveQuantity | None = None

    @field_validator("ordered_quantity")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class PostingFilters(BatchPage):
    search: Search | None = None
    sort_by: Literal["created_at", "posted_on"] = "created_at"
    sort_order: Literal["asc", "desc"] = "desc"
