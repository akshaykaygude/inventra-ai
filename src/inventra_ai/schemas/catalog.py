"""Shared catalog validation and pagination."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
)


def clean_text(value: str) -> str:
    """Reject null bytes before values reach PostgreSQL."""
    if "\x00" in value:
        raise ValueError("Text must not contain a null byte")
    return value


def normalize_sku(value: object) -> object:
    """Uppercase ASCII SKUs without converting lookalike Unicode characters."""
    if isinstance(value, str) and value.isascii():
        return value.strip().upper()
    return value


def exact_price(value: object) -> object:
    """Avoid JSON floating-point conversion by accepting strings or integers."""
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError("Use a decimal string or a whole number for prices")
    return value


CategoryName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=150),
    AfterValidator(clean_text),
]
ProductName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
    AfterValidator(clean_text),
]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=10000),
    AfterValidator(clean_text),
]
Brand = CategoryName
Sku = Annotated[
    str,
    StringConstraints(max_length=100, pattern=r"^[A-Z0-9][A-Z0-9._-]*$"),
    BeforeValidator(normalize_sku),
]
Barcode = Annotated[str, StringConstraints(max_length=100, pattern=r"^[0-9]+$")]
Price = Annotated[
    Decimal,
    Field(ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False),
    BeforeValidator(exact_price),
]
Currency = Literal["INR", "USD", "EUR", "GBP"]
Unit = Literal[
    "each",
    "box",
    "pack",
    "strip",
    "bottle",
    "vial",
    "tablet",
    "capsule",
    "g",
    "kg",
    "ml",
    "l",
]
Search = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
    AfterValidator(clean_text),
]


class CatalogInput(BaseModel):
    """Reject fields outside the API contract."""

    model_config = ConfigDict(extra="forbid")


class PageFilters(CatalogInput):
    """Bound page sizes and share list filter fields."""

    search: Search | None = None
    is_active: bool | None = None
    page: int = Field(default=1, ge=1, le=2_147_483_647)
    page_size: int = Field(default=20, ge=1, le=100)


class PageMetadata(BaseModel):
    """Pagination information shared by catalog responses."""

    total: int
    page: int
    page_size: int
    total_pages: int
