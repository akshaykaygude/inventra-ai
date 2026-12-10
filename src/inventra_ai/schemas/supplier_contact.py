"""SupplierContact request, response and listing schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    ConfigDict,
    field_validator,
)

from inventra_ai.schemas.catalog import (
    CatalogInput,
    PageFilters,
    PageMetadata,
)
from inventra_ai.schemas.supplier import Email, Phone, Text100, Text150


class SupplierContactFields(CatalogInput):
    full_name: Text150
    designation: Text100 | None = None
    email: Email | None = None
    phone: Phone | None = None
    is_primary: bool = False
    is_active: bool = True


class SupplierContactCreate(SupplierContactFields):
    pass


class SupplierContactUpdate(CatalogInput):
    full_name: Text150 | None = None
    designation: Text100 | None = None
    email: Email | None = None
    phone: Phone | None = None
    is_primary: bool | None = None
    is_active: bool | None = None

    @field_validator("full_name", "is_primary", "is_active")
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class SupplierContactResponse(SupplierContactFields):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
    supplier_id: UUID


class SupplierContactFilters(PageFilters):
    is_primary: bool | None = None
    sort_by: Literal["full_name", "created_at", "updated_at"] = "full_name"
    sort_order: Literal["asc", "desc"] = "asc"


class PaginatedSupplierContactResponse(PageMetadata):
    items: list[SupplierContactResponse]
