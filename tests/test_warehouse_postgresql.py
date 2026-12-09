"""Admin warehouse workflows and database invariants in PostgreSQL."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from inventra_ai.core.config import Settings
from inventra_ai.core.security import create_access_token, hash_password
from inventra_ai.db.session import create_session_factory
from inventra_ai.models import Admin, StorageZone, Warehouse
from inventra_ai.schemas.storage_zone import StorageZoneCreate, StorageZoneUpdate
from inventra_ai.schemas.warehouse import WarehouseCreate, WarehouseUpdate
from inventra_ai.services.catalog import CatalogConflict
from inventra_ai.services.storage_zone import create_zone, update_zone
from inventra_ai.services.warehouse import create_warehouse, update_warehouse

pytestmark = pytest.mark.postgresql
ROOT = "/api/v1"
ADDRESS = {
    "name": "Depot % East",
    "code": " wh-a ",
    "address_line_1": "Main Road",
    "city": "Nashik",
    "state": "MH",
    "postal_code": "0010",
}
ZONE = {
    "code": " z-a ",
    "name": "Cold",
    "storage_type": "REFRIGERATED",
    "min_temperature_c": "2.00",
    "max_temperature_c": "8.00",
}
BIN = {"code": " b-a ", "name": "Bin % top", "aisle": "A", "rack": "R", "shelf": "S"}


@pytest.fixture
def location_schema(alembic_config: Config) -> Iterator[None]:
    command.upgrade(alembic_config, "head")
    try:
        yield
    finally:
        command.downgrade(alembic_config, "base")


@pytest.fixture
def client(
    location_schema: None, postgres_settings: Settings, postgres_engine: Engine
) -> Iterator[TestClient]:
    from inventra_ai.main import create_app

    settings = Settings(
        database_url=postgres_settings.database_url, jwt_secret_key=token_urlsafe(32)
    )
    active_id, inactive_id = uuid4(), uuid4()
    password_hash = hash_password(token_urlsafe(32))
    with create_session_factory(postgres_engine).begin() as session:
        for uid, email, active in (
            (active_id, "active@example.com", True),
            (inactive_id, "inactive@example.com", False),
        ):
            session.add(
                Admin(
                    id=uid,
                    email=email,
                    full_name="Test Admin",
                    password_hash=password_hash,
                    is_active=active,
                )
            )
    with TestClient(create_app(settings)) as api:
        path = ROOT + "/warehouses"
        assert api.get(path).status_code == 401
        assert (
            api.get(path, headers={"Authorization": "Bearer invalid"}).status_code
            == 401
        )
        api.headers["Authorization"] = (
            f"Bearer {create_access_token(inactive_id, settings)}"
        )
        assert api.get(path).status_code == 403
        api.headers["Authorization"] = (
            f"Bearer {create_access_token(active_id, settings)}"
        )
        yield api


def create(client: TestClient, path: str, body: dict[str, object]) -> dict:
    response = client.post(path, json=body)
    assert response.status_code == 201
    return response.json()


def test_warehouse_http(client: TestClient) -> None:
    path = ROOT + "/warehouses"
    first = create(client, path, ADDRESS)
    warehouse = f"{path}/{first['id']}"
    assert client.get(warehouse).json() == first
    assert client.get(path + "/code/wh-a").json() == first
    assert first["postal_code"] == "0010"
    assert client.post(path, json=ADDRESS | {"code": "WH-A"}).status_code == 409
    assert client.patch(warehouse, json={"latitude": "1"}).status_code == 422
    assert (
        client.patch(warehouse, json={"latitude": "1", "longitude": "2"}).status_code
        == 200
    )
    assert client.patch(warehouse, json={"latitude": None}).status_code == 422
    assert (
        client.patch(warehouse, json={"latitude": None, "longitude": None}).status_code
        == 200
    )
    assert client.patch(warehouse, json={"code": "new"}).status_code == 422
    create(client, path, ADDRESS | {"name": "West", "code": "WH-B"})
    result = client.get(
        path,
        params={
            "city": "nashik",
            "state": "mh",
            "country": "in",
            "page_size": 1,
            "page": 2,
            "sort_by": "code",
        },
    ).json()
    assert (result["total"], result["total_pages"], result["items"][0]["code"]) == (
        2,
        2,
        "WH-B",
    )
    assert client.get(path, params={"search": "%"}).json()["total"] == 1


def test_nested_scope_and_temperatures(client: TestClient) -> None:
    path = ROOT + "/warehouses"
    first = create(client, path, ADDRESS)
    second = create(client, path, ADDRESS | {"code": "WH-B"})
    first_zones = f"{path}/{first['id']}/zones"
    second_zones = f"{path}/{second['id']}/zones"
    zone = create(client, first_zones, ZONE)
    other = create(client, second_zones, ZONE)
    assert client.post(first_zones, json=ZONE).status_code == 409
    assert client.post(f"{path}/{uuid4()}/zones", json=ZONE).status_code == 404
    assert (
        client.get(
            first_zones, params={"storage_type": "REFRIGERATED", "search": "cold"}
        ).json()["items"][0]["id"]
        == zone["id"]
    )
    zone_path = f"{ROOT}/storage-zones/{zone['id']}"
    assert client.get(zone_path).json() == zone
    assert client.patch(zone_path, json={"max_temperature_c": "10"}).status_code == 200
    assert client.patch(zone_path, json={"max_temperature_c": "1"}).status_code == 422
    assert client.patch(zone_path, json={"min_temperature_c": None}).status_code == 422
    assert (
        client.patch(zone_path, json={"warehouse_id": second["id"]}).status_code == 422
    )
    bins = zone_path + "/bins"
    record = create(client, bins, BIN)
    create(client, f"{ROOT}/storage-zones/{other['id']}/bins", BIN)
    assert client.post(bins, json=BIN).status_code == 409
    assert (
        client.post(f"{ROOT}/storage-zones/{uuid4()}/bins", json=BIN).status_code == 404
    )
    create(client, bins, BIN | {"code": "B-B", "name": "Bottom"})
    result = client.get(
        bins,
        params={"aisle": "a", "rack": "r", "shelf": "s", "page_size": 1, "search": "%"},
    ).json()
    assert result["total"] == 1
    assert result["items"][0]["location_identifier"] == "WH-A/Z-A/B-A"
    target = f"{ROOT}/storage-bins/{record['id']}"
    assert client.get(target).json() == record
    assert client.patch(target, json={"shelf": None}).json()["shelf"] is None
    assert client.patch(target, json={"code": "new"}).status_code == 422
    assert client.patch(target, json={"zone_id": other["id"]}).status_code == 422


def test_status_sequence(client: TestClient) -> None:
    warehouse = create(client, ROOT + "/warehouses", ADDRESS)
    w = f"{ROOT}/warehouses/{warehouse['id']}"
    zone = create(client, w + "/zones", ZONE)
    z = f"{ROOT}/storage-zones/{zone['id']}"
    record = create(client, z + "/bins", BIN)
    b = f"{ROOT}/storage-bins/{record['id']}"
    assert client.post(w + "/deactivate").status_code == 409
    assert client.post(z + "/deactivate").status_code == 409
    for path in (b, z, w):
        for _ in range(2):
            assert client.post(path + "/deactivate").json()["is_active"] is False
    assert client.post(z + "/activate").status_code == 409
    assert client.post(b + "/activate").status_code == 409
    assert client.post(z + "/bins", json=BIN | {"code": "B-NEW"}).status_code == 409
    assert client.post(w + "/zones", json=ZONE | {"code": "Z-NEW"}).status_code == 409
    for path in (w, z, b):
        for _ in range(2):
            assert client.post(path + "/activate").json()["is_active"] is True


def test_lock_order_and_duplicate_rollback(
    location_schema: None, postgres_engine: Engine
) -> None:
    factory = create_session_factory(postgres_engine)
    warehouse_data = WarehouseCreate.model_validate(ADDRESS)
    with factory() as session:
        warehouse = create_warehouse(session, warehouse_data)
        zone = create_zone(
            session,
            warehouse.id,
            StorageZoneCreate.model_validate(
                ZONE | {"is_active": False},
            ),
        )

    def race(*operations):
        barrier = Barrier(2)

        def attempt(operation):
            barrier.wait(timeout=10)
            with factory() as session:
                try:
                    operation(session)
                except CatalogConflict:
                    assert not session.in_transaction()
                    return False
            return True

        with ThreadPoolExecutor(max_workers=2) as workers:
            return sorted(workers.map(attempt, operations))

    assert race(
        lambda session: update_warehouse(
            session, warehouse.id, WarehouseUpdate(is_active=False)
        ),
        lambda session: update_zone(
            session, zone.id, StorageZoneUpdate(is_active=True)
        ),
    ) == [False, True]
    new = StorageZoneCreate.model_validate(ZONE | {"code": "Z-B", "is_active": False})
    assert race(
        lambda session: create_zone(session, warehouse.id, new),
        lambda session: create_zone(session, warehouse.id, new),
    ) == [False, True]
    with factory() as session:
        assert (
            not session.get(StorageZone, zone.id).is_active
            or session.get(Warehouse, warehouse.id).is_active
        )
    with pytest.raises(IntegrityError), factory.begin() as session:
        session.execute(delete(Warehouse).where(Warehouse.id == warehouse.id))
    with pytest.raises(IntegrityError), factory.begin() as session:
        session.execute(
            text("UPDATE warehouses SET latitude = 1 WHERE id = :id"),
            {"id": warehouse.id},
        )
    with pytest.raises(IntegrityError), factory.begin() as session:
        session.execute(
            text("UPDATE storage_zones SET min_temperature_c = -274 WHERE id = :id"),
            {"id": zone.id},
        )
