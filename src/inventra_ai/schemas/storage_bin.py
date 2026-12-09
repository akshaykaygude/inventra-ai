"""Bin inputs, scoped filters and location identifiers."""

from uuid import UUID

from inventra_ai.schemas.catalog import PageMetadata
from inventra_ai.schemas.location import (
    LocationCreate,
    LocationFilters,
    LocationResponse,
    LocationUpdate,
    ShortText,
)


class StorageBinCreate(LocationCreate):
    aisle: ShortText | None = None
    rack: ShortText | None = None
    shelf: ShortText | None = None


class StorageBinUpdate(LocationUpdate):
    aisle: ShortText | None = None
    rack: ShortText | None = None
    shelf: ShortText | None = None


class StorageBinResponse(StorageBinCreate, LocationResponse):
    zone_id: UUID
    location_identifier: str


class StorageBinFilters(LocationFilters):
    aisle: ShortText | None = None
    rack: ShortText | None = None
    shelf: ShortText | None = None


class PaginatedStorageBinResponse(PageMetadata):
    items: list[StorageBinResponse]
