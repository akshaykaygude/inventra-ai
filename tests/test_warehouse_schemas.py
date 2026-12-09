"""Warehouse and location input validation."""

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from inventra_ai.schemas.storage_bin import StorageBinUpdate
from inventra_ai.schemas.storage_zone import StorageZoneCreate, StorageZoneUpdate
from inventra_ai.schemas.warehouse import (
    WarehouseCreate,
    WarehouseFilters,
    WarehouseUpdate,
)

WAREHOUSE = {
    "name": "Test",
    "code": " wh-01 ",
    "address_line_1": "Main Road",
    "city": "Nashik",
}


def test_warehouse_normalization() -> None:
    warehouse = WarehouseCreate.model_validate(
        WAREHOUSE
        | {
            "country": " in ",
            "postal_code": "00014",
            "latitude": "90",
            "longitude": "-180",
        }
    )
    assert warehouse.code == "WH-01"
    assert warehouse.country == "IN"
    assert warehouse.postal_code == "00014"
    assert warehouse.latitude == Decimal("90")


@pytest.mark.parametrize(
    "changes",
    [
        {"country": "ZZ"},
        {"latitude": "10"},
        {"longitude": "180.01", "latitude": "1"},
        {"longitude": "1", "latitude": "NaN"},
        {"longitude": "0", "latitude": "1.1234567"},
        {"code": "a/b"},
        {"name": "  "},
        {"city": None},
    ],
)
def test_invalid_warehouse(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        WarehouseCreate.model_validate(WAREHOUSE | changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"storage_type": "UNKNOWN"},
        {"storage_type": "REFRIGERATED"},
        {"storage_type": "FROZEN", "min_temperature_c": "-20"},
        {"min_temperature_c": "-274", "max_temperature_c": "0"},
        {"min_temperature_c": "2", "max_temperature_c": "1"},
        {"min_temperature_c": "NaN", "max_temperature_c": "1"},
        {"min_temperature_c": "0.001", "max_temperature_c": "1"},
    ],
)
def test_invalid_zone(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        StorageZoneCreate.model_validate(
            {"storage_type": "GENERAL", "code": "Z1", "name": "Zone"} | changes,
        )


def test_update_omission_and_immutability() -> None:
    assert StorageZoneUpdate().model_dump(exclude_unset=True) == {}
    assert StorageZoneUpdate(min_temperature_c=None).model_dump(exclude_unset=True) == {
        "min_temperature_c": None,
    }
    for model, data in (
        (WarehouseUpdate, {"country": None}),
        (WarehouseUpdate, {"code": "NEW"}),
        (StorageZoneUpdate, {"warehouse_id": uuid4()}),
        (StorageBinUpdate, {"zone_id": uuid4()}),
        (StorageBinUpdate, {"code": "NEW"}),
        (WarehouseFilters, {"sort_by": "address"}),
        (WarehouseFilters, {"page_size": 101}),
    ):
        with pytest.raises(ValidationError):
            model.model_validate(data)
