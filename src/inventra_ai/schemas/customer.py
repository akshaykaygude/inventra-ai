"""Customer input and output schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, field_validator

from inventra_ai.schemas.catalog import CatalogInput, PageFilters, PageMetadata
from inventra_ai.schemas.supplier import (
    Country,
    Email,
    Gstin,
    Phone,
    SupplierCode,
    Text20,
    Text100,
    Text150,
    Text255,
)

CustomerType = Literal["INDIVIDUAL", "BUSINESS"]


class CustomerUpdate(CatalogInput):
    name: Text150 | None = None
    customer_type: CustomerType | None = None
    country: Country | None = None
    is_active: bool | None = None
    business_name: Text255 | None = None
    email: Email | None = None
    phone: Phone | None = None
    gstin: Gstin | None = None
    address_line_1: Text255 | None = None
    address_line_2: Text255 | None = None
    city: Text100 | None = None
    state: Text100 | None = None
    postal_code: Text20 | None = None

    @field_validator("name", "customer_type", "country", "is_active")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class CustomerCreate(CustomerUpdate):
    code: SupplierCode
    name: Text150
    customer_type: CustomerType
    country: Country = "IN"
    is_active: bool = True


class CustomerResponse(CustomerCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class CustomerFilters(PageFilters):
    customer_type: CustomerType | None = None
    country: Country | None = None
    sort_by: Literal["code", "name", "created_at"] = "name"
    sort_order: Literal["asc", "desc"] = "asc"


class PaginatedCustomers(PageMetadata):
    items: list[CustomerResponse]
