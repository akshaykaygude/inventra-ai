"""Warehouse addresses and paired coordinate validation."""

from decimal import Decimal
from typing import Annotated, Self

from pycountry import countries
from pydantic import (
    AfterValidator,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from inventra_ai.schemas.catalog import PageMetadata, clean_text
from inventra_ai.schemas.location import (
    LocationCreate,
    LocationFilters,
    LocationResponse,
    LocationUpdate,
)

Address = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
    AfterValidator(clean_text),
]
Locality = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(clean_text),
]
PostalCode = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=20),
    AfterValidator(clean_text),
]
Latitude = Annotated[Decimal, Field(ge=-90, le=90, max_digits=9, decimal_places=6)]
Longitude = Annotated[Decimal, Field(ge=-180, le=180, max_digits=9, decimal_places=6)]


def validate_country(value: str) -> str:
    if not value.isascii() or countries.get(alpha_2=value.strip().upper()) is None:
        raise ValueError("Use an ISO 3166-1 alpha-2 country code")
    return value.strip().upper()


Country = Annotated[str, AfterValidator(validate_country)]


class WarehouseCreate(LocationCreate):
    address_line_1: Address
    address_line_2: Address | None = None
    city: Locality
    state: Locality | None = None
    country: Country = "IN"
    postal_code: PostalCode | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="after")
    def check_coordinates(self) -> Self:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Supply both coordinates or neither")
        return self


class WarehouseUpdate(LocationUpdate):
    address_line_1: Address | None = None
    address_line_2: Address | None = None
    city: Locality | None = None
    state: Locality | None = None
    country: Country | None = None
    postal_code: PostalCode | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @field_validator("address_line_1", "city", "country")
    @classmethod
    def reject_null_address(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class WarehouseResponse(WarehouseCreate, LocationResponse):
    """Warehouse record including database identity and timestamps."""


class WarehouseFilters(LocationFilters):
    city: Locality | None = None
    state: Locality | None = None
    country: Country | None = None


class PaginatedWarehouseResponse(PageMetadata):
    items: list[WarehouseResponse]
