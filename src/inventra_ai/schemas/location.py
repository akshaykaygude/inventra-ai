"""Common location input, filters and pagination."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    StringConstraints,
    field_validator,
)

from inventra_ai.schemas.catalog import (
    CatalogInput,
    CategoryName,
    Description,
    PageFilters,
    PageMetadata,
    clean_text,
    normalize_sku,
)

Code = Annotated[
    str,
    StringConstraints(max_length=50, pattern=r"^[A-Z0-9][A-Z0-9._-]*$"),
    BeforeValidator(normalize_sku),
]
ShortText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
    AfterValidator(clean_text),
]


class LocationCreate(CatalogInput):
    code: Code
    name: CategoryName
    description: Description | None = None
    is_active: bool = True


class LocationUpdate(CatalogInput):
    name: CategoryName | None = None
    description: Description | None = None
    is_active: bool | None = None

    @field_validator("name", "is_active")
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class LocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class LocationFilters(PageFilters):
    sort_by: Literal["code", "name", "created_at", "updated_at"] = "code"
    sort_order: Literal["asc", "desc"] = "asc"


def page_metadata(total: int, filters: LocationFilters) -> PageMetadata:
    return PageMetadata(
        total=total,
        page=filters.page,
        page_size=filters.page_size,
        total_pages=(total + filters.page_size - 1) // filters.page_size,
    )
