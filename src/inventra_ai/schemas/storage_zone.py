"""Storage classification and temperature requirements."""

from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from inventra_ai.schemas.catalog import PageMetadata
from inventra_ai.schemas.location import (
    LocationCreate,
    LocationFilters,
    LocationResponse,
    LocationUpdate,
)

StorageType = Literal[
    "GENERAL",
    "AMBIENT",
    "REFRIGERATED",
    "FROZEN",
    "QUARANTINE",
    "DAMAGED",
    "RETURNS",
]
Temperature = Annotated[
    Decimal,
    Field(
        ge=Decimal("-273.15"),
        le=Decimal("9999.99"),
        max_digits=6,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]


class StorageZoneCreate(LocationCreate):
    storage_type: StorageType
    min_temperature_c: Temperature | None = None
    max_temperature_c: Temperature | None = None

    @model_validator(mode="after")
    def check_temperature_bounds(self) -> Self:
        minimum, maximum = self.min_temperature_c, self.max_temperature_c
        if minimum is None or maximum is None:
            if minimum != maximum or self.storage_type in {"REFRIGERATED", "FROZEN"}:
                raise ValueError("Supply both temperature bounds for this zone")
        elif minimum > maximum:
            raise ValueError("Minimum temperature must not exceed maximum temperature")
        return self


class StorageZoneUpdate(LocationUpdate):
    storage_type: StorageType | None = None
    min_temperature_c: Temperature | None = None
    max_temperature_c: Temperature | None = None

    @field_validator("storage_type")
    @classmethod
    def reject_null_type(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class StorageZoneResponse(StorageZoneCreate, LocationResponse):
    warehouse_id: UUID


class StorageZoneFilters(LocationFilters):
    storage_type: StorageType | None = None


class PaginatedStorageZoneResponse(PageMetadata):
    items: list[StorageZoneResponse]
