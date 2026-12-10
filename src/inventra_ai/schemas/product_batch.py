"""Batch input, filters and projected expiry responses."""

import re
from datetime import date, datetime
from enum import StrEnum
from string import ascii_lowercase, ascii_uppercase
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BeforeValidator, Field, model_validator

from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.schemas.catalog import (
    CatalogInput,
    Description,
    PageMetadata,
    Search,
    clean_text,
)
from inventra_ai.schemas.supplier import text_length

ASCII_UPPER = str.maketrans(ascii_lowercase, ascii_uppercase)


def normalize_batch_number(value: str) -> str:
    return clean_text(value).translate(ASCII_UPPER)


def date_only(value: object) -> object:
    if type(value) is date:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return value
    raise ValueError("Use a calendar date in YYYY-MM-DD format")


BatchNumber = Annotated[str, text_length(100), AfterValidator(normalize_batch_number)]
SupplierBatchNumber = Annotated[str, text_length(100), AfterValidator(clean_text)]
CalendarDate = Annotated[date, BeforeValidator(date_only)]
Reason = Annotated[str, text_length(1000), AfterValidator(clean_text)]


class ExpiryStatus(StrEnum):
    NOT_APPLICABLE = "NOT_APPLICABLE"
    EXPIRED = "EXPIRED"
    CRITICAL = "CRITICAL"
    NEAR_EXPIRY = "NEAR_EXPIRY"
    VALID = "VALID"


class ProductBatchUpdate(CatalogInput):
    supplier_batch_number: SupplierBatchNumber | None = None
    manufacturing_date: CalendarDate | None = None
    notes: Description | None = None


class ProductBatchCreate(ProductBatchUpdate):
    batch_number: BatchNumber
    supplier_product_id: UUID | None = None
    expiry_date: CalendarDate | None = None

    @model_validator(mode="after")
    def validate_date_order(self) -> Self:
        if self.manufacturing_date and self.expiry_date:
            if self.manufacturing_date > self.expiry_date:
                raise ValueError("Manufacturing date must not exceed expiry date")
        return self


class BatchLifecycleTransition(CatalogInput):
    reason: Reason


class BatchExpiryCorrection(BatchLifecycleTransition):
    expiry_date: CalendarDate | None


class BatchReference(CatalogInput):
    as_of_date: CalendarDate | None = None


class BatchCriteria(BatchReference):
    search: Search | None = None
    product_id: UUID | None = None
    supplier_id: UUID | None = None
    supplier_product_id: UUID | None = None
    batch_number: BatchNumber | None = None
    lifecycle_status: BatchStatus | None = None
    expiry_status: ExpiryStatus | None = None
    expiry_date_from: CalendarDate | None = None
    expiry_date_to: CalendarDate | None = None
    manufacturing_date_from: CalendarDate | None = None
    manufacturing_date_to: CalendarDate | None = None

    @model_validator(mode="after")
    def validate_ranges(self) -> Self:
        for start, end in (
            (self.expiry_date_from, self.expiry_date_to),
            (self.manufacturing_date_from, self.manufacturing_date_to),
        ):
            if start and end and start > end:
                raise ValueError("A date range start must not exceed its end")
        return self


class BatchPage(CatalogInput):
    page: int = Field(default=1, ge=1, le=2_147_483_647)
    page_size: int = Field(default=20, ge=1, le=100)
    sort_order: Literal["asc", "desc"] = "asc"


class BatchFilters(BatchCriteria, BatchPage):
    sort_by: Literal[
        "batch_number",
        "expiry_date",
        "manufacturing_date",
        "created_at",
        "updated_at",
        "lifecycle_status",
    ] = "expiry_date"


class ProductBatchResponse(CatalogInput):
    id: UUID
    product_id: UUID
    supplier_product_id: UUID | None
    batch_number: str
    supplier_batch_number: str | None
    manufacturing_date: date | None
    expiry_date: date | None
    notes: str | None
    lifecycle_status: BatchStatus
    created_at: datetime
    updated_at: datetime
    as_of_date: date
    expiry_status: ExpiryStatus
    days_until_expiry: int | None


class PaginatedProductBatchResponse(PageMetadata):
    as_of_date: date
    items: list[ProductBatchResponse]
