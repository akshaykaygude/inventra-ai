"""Category inputs, filters and responses."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from inventra_ai.schemas.catalog import (
    CatalogInput,
    CategoryName,
    Description,
    PageMetadata,
)


class CategoryCreate(CatalogInput):
    name: CategoryName
    description: Description | None = None
    is_active: bool = True


class CategoryUpdate(CatalogInput):
    name: CategoryName | None = None
    description: Description | None = None
    is_active: bool | None = None

    @field_validator("name", "is_active")
    @classmethod
    def reject_explicit_null(cls, value: str | bool | None) -> str | bool:
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PaginatedCategoryResponse(PageMetadata):
    items: list[CategoryResponse]
