"""Supplier request, response and listing schemas."""

import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

import pycountry
from pydantic import (
    AfterValidator,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    StringConstraints,
    TypeAdapter,
    field_validator,
)

from inventra_ai.schemas.catalog import (
    CatalogInput,
    Description,
    PageFilters,
    PageMetadata,
    clean_text,
    normalize_sku,
)


def text_length(max_length: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


Text20 = Annotated[str, text_length(20), AfterValidator(clean_text)]
Text100 = Annotated[str, text_length(100), AfterValidator(clean_text)]
Text150 = Annotated[str, text_length(150), AfterValidator(clean_text)]
Text255 = Annotated[str, text_length(255), AfterValidator(clean_text)]
Phone = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=30, pattern=r"^\+?[0-9][0-9 ().-]*$"
    ),
]
Days = Annotated[int, Field(ge=0, le=2_147_483_647)]


def uppercase(value: str) -> str:
    if not value.isascii():
        raise ValueError("Country codes must use ASCII letters")
    return value.upper()


def validate_country(value: str) -> str:
    if pycountry.countries.get(alpha_2=value) is None:
        raise ValueError("Use an ISO 3166-1 alpha-2 country code")
    return value


def validate_website(value: str) -> str:
    url = TypeAdapter(HttpUrl).validate_python(value)
    if url.username is not None or url.password is not None:
        raise ValueError("Website must not contain credentials")
    return value


SupplierCode = Annotated[
    str,
    StringConstraints(max_length=50, pattern=r"^[A-Z0-9][A-Z0-9._-]*$"),
    BeforeValidator(normalize_sku),
]
Country = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=2),
    AfterValidator(uppercase),
    AfterValidator(validate_country),
]
Website = Annotated[str, text_length(500), AfterValidator(validate_website)]
Email = Annotated[EmailStr, Field(max_length=254)]

GSTIN_PATTERN = re.compile(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]")


def validate_gstin(value: str) -> str:
    if not value.isascii():
        raise ValueError("GSTIN must use ASCII letters and digits")
    value = value.upper()
    if not GSTIN_PATTERN.fullmatch(value):
        raise ValueError("Invalid GSTIN structure")
    return value


Gstin = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=15, max_length=15),
    AfterValidator(validate_gstin),
]


class SupplierFields(CatalogInput):
    name: Text150
    business_name: Text255 | None = None
    description: Description | None = None
    email: Email | None = None
    phone: Phone | None = None
    website: Website | None = None
    gstin: Gstin | None = None
    tax_id: Text100 | None = None
    address_line_1: Text255
    address_line_2: Text255 | None = None
    city: Text100
    state: Text100 | None = None
    country: Country = "IN"
    postal_code: Text20 | None = None
    payment_terms_days: Days = 0
    is_active: bool = True


class SupplierCreate(SupplierFields):
    code: SupplierCode


class SupplierUpdate(CatalogInput):
    name: Text150 | None = None
    business_name: Text255 | None = None
    description: Description | None = None
    email: Email | None = None
    phone: Phone | None = None
    website: Website | None = None
    gstin: Gstin | None = None
    tax_id: Text100 | None = None
    address_line_1: Text255 | None = None
    address_line_2: Text255 | None = None
    city: Text100 | None = None
    state: Text100 | None = None
    country: Country | None = None
    postal_code: Text20 | None = None
    payment_terms_days: Days | None = None
    is_active: bool | None = None

    @field_validator(
        "name", "address_line_1", "city", "country", "payment_terms_days", "is_active"
    )
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class SupplierResponse(SupplierFields):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
    code: str


class SupplierFilters(PageFilters):
    city: Text100 | None = None
    state: Text100 | None = None
    country: Country | None = None
    gstin: Gstin | None = None
    sort_by: Literal["code", "name", "city", "created_at", "updated_at"] = "name"
    sort_order: Literal["asc", "desc"] = "asc"


class PaginatedSupplierResponse(PageMetadata):
    items: list[SupplierResponse]
