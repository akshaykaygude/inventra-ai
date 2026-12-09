"""Catalog API and transaction tests on disposable PostgreSQL."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from inventra_ai.core.config import Settings
from inventra_ai.core.security import create_access_token
from inventra_ai.db.session import create_session_factory
from inventra_ai.models import Admin, Category, Product
from inventra_ai.schemas.category import CategoryCreate, CategoryUpdate
from inventra_ai.schemas.product import ProductCreate
from inventra_ai.services.catalog import CatalogConflict
from inventra_ai.services.category import create_category, update_category
from inventra_ai.services.product import create_product

pytestmark = pytest.mark.postgresql
BASE = "/api/v1"


@pytest.fixture
def catalog_schema(alembic_config: Config) -> Iterator[None]:
    command.upgrade(alembic_config, "head")
    try:
        yield
    finally:
        command.downgrade(alembic_config, "base")


@pytest.fixture
def catalog_client(
    catalog_schema: None, postgres_settings: Settings, postgres_engine: Engine
) -> Iterator[tuple[TestClient, dict[str, str], dict[str, str]]]:
    from inventra_ai.core.security import hash_password
    from inventra_ai.main import create_app

    settings = Settings(
        database_url=postgres_settings.database_url, jwt_secret_key=token_urlsafe(32)
    )
    active_id, inactive_id = uuid4(), uuid4()
    password_hash = hash_password(token_urlsafe(24))
    with create_session_factory(postgres_engine).begin() as session:
        session.add_all(
            [
                Admin(
                    id=active_id,
                    email="active@example.com",
                    full_name="Active Admin",
                    password_hash=password_hash,
                ),
                Admin(
                    id=inactive_id,
                    email="inactive@example.com",
                    full_name="Inactive Admin",
                    password_hash=password_hash,
                    is_active=False,
                ),
            ]
        )
    with TestClient(create_app(settings)) as client:
        active = {"Authorization": f"Bearer {create_access_token(active_id, settings)}"}
        inactive = {
            "Authorization": f"Bearer {create_access_token(inactive_id, settings)}"
        }
        yield client, active, inactive


def product_body(category_id: str, **updates: object) -> dict:
    return {
        "category_id": category_id,
        "name": "Example",
        "sku": " ex-1 ",
        "unit_of_measure": "box",
        "cost_price": "10.50",
        "selling_price": "9.75",
    } | updates


def test_category_api(catalog_client) -> None:
    client, headers, _ = catalog_client
    path = BASE + "/categories"
    response = client.post(
        path, json={"name": " Pharma ", "description": "Old"}, headers=headers
    )
    assert response.status_code == 201
    category = response.json()
    target = path + "/" + category["id"]
    assert category["name"] == "Pharma"
    assert client.get(target, headers=headers).json() == category
    assert client.get(f"{path}/{uuid4()}", headers=headers).status_code == 404
    assert (
        client.post(path, json={"name": "pharma"}, headers=headers).status_code == 409
    )
    updated = client.patch(target, json={"description": None}, headers=headers)
    assert updated.json()["description"] is None
    assert client.patch(target, json={"name": None}, headers=headers).status_code == 422
    assert (
        client.post(
            path, json={"name": "Pharma % Supplies"}, headers=headers
        ).status_code
        == 201
    )
    page = client.get(
        path, params={"search": "pharma", "page_size": 1, "page": 2}, headers=headers
    ).json()
    assert (page["total"], page["page"], page["total_pages"]) == (2, 2, 2)
    assert page["items"][0]["name"] == "Pharma % Supplies"
    assert (
        client.get(path, params={"search": "%"}, headers=headers).json()["total"] == 1
    )
    for action, state in (("deactivate", False), ("activate", True)):
        first = client.post(f"{target}/{action}", headers=headers)
        second = client.post(f"{target}/{action}", headers=headers)
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json()
        assert second.json()["is_active"] is state


def test_product_api_and_filters(catalog_client) -> None:
    client, headers, _ = catalog_client
    category_id = client.post(
        BASE + "/categories", json={"name": "Retail"}, headers=headers
    ).json()["id"]
    path = BASE + "/products"
    data = product_body(
        category_id, barcode="00012", brand="Sample", requires_expiry_tracking=True
    )
    response = client.post(path, json=data, headers=headers)
    assert response.status_code == 201
    product = response.json()
    target = path + "/" + product["id"]
    assert (product["sku"], product["barcode"], product["selling_price"]) == (
        "EX-1",
        "00012",
        "9.75",
    )
    for lookup in (target, path + "/sku/ex-1", path + "/barcode/00012"):
        assert client.get(lookup, headers=headers).json() == product
    assert client.post(path, json=data, headers=headers).status_code == 409
    duplicate_barcode = data | {"sku": "EX-2"}
    assert client.post(path, json=duplicate_barcode, headers=headers).status_code == 409
    for sku, price in (("EX-2", "11.00"), ("EX-3", "12.00")):
        created = client.post(
            path,
            json=product_body(
                category_id,
                sku=sku,
                selling_price=price,
                brand="Sample",
                requires_expiry_tracking=True,
            ),
            headers=headers,
        )
        assert created.status_code == 201
    filtered = client.get(
        path,
        params={
            "search": "sample",
            "brand": "sample",
            "category_id": category_id,
            "is_active": "true",
            "requires_expiry_tracking": "true",
            "min_price": "10",
            "max_price": "12",
            "sort_by": "selling_price",
            "sort_order": "desc",
            "page_size": 1,
        },
        headers=headers,
    ).json()
    assert filtered["total"] == filtered["total_pages"] == 2
    assert filtered["items"][0]["sku"] == "EX-3"
    assert (
        client.get(path, params={"search": "00012"}, headers=headers).json()["total"]
        == 1
    )
    assert (
        client.get(
            path, params={"min_price": "12", "max_price": "1"}, headers=headers
        ).status_code
        == 422
    )
    modified = client.patch(
        target, json={"barcode": None, "selling_price": "8.25"}, headers=headers
    )
    assert modified.status_code == 200
    assert modified.json()["selling_price"] == "8.25"
    assert modified.json()["barcode"] is None
    assert client.get(path + "/barcode/00012", headers=headers).status_code == 404
    zero = client.patch(target, json={"cost_price": "-0.00"}, headers=headers)
    assert zero.json()["cost_price"] == "0.00"
    assert client.get(target, headers=headers).json()["cost_price"] == "0.00"
    assert (
        client.patch(target, json={"cost_price": "-1"}, headers=headers).status_code
        == 422
    )
    assert (
        client.post(path, json=product_body(str(uuid4())), headers=headers).status_code
        == 404
    )


def test_catalog_authorization_and_state(catalog_client) -> None:
    client, headers, inactive = catalog_client
    for resource in ("categories", "products"):
        endpoint = f"{BASE}/{resource}"
        assert client.get(endpoint).status_code == 401
        assert (
            client.get(endpoint, headers={"Authorization": "Bearer bad"}).status_code
            == 401
        )
        assert client.get(endpoint, headers=inactive).status_code == 403
    category = client.post(
        BASE + "/categories", json={"name": "Test"}, headers=headers
    ).json()
    category_path = f"{BASE}/categories/{category['id']}"
    product = client.post(
        BASE + "/products", json=product_body(category["id"]), headers=headers
    ).json()
    product_path = f"{BASE}/products/{product['id']}"
    assert (
        client.post(category_path + "/deactivate", headers=headers).status_code == 409
    )
    assert (
        client.patch(
            category_path, json={"is_active": False}, headers=headers
        ).status_code
        == 409
    )
    for _ in range(2):
        assert (
            client.post(product_path + "/deactivate", headers=headers).json()[
                "is_active"
            ]
            is False
        )
    assert (
        client.post(category_path + "/deactivate", headers=headers).status_code == 200
    )
    assert client.post(product_path + "/activate", headers=headers).status_code == 409
    assert (
        client.patch(
            product_path, json={"is_active": True}, headers=headers
        ).status_code
        == 409
    )
    assert (
        client.post(
            BASE + "/products",
            json=product_body(category["id"], sku="other"),
            headers=headers,
        ).status_code
        == 409
    )
    assert client.post(category_path + "/activate", headers=headers).status_code == 200
    for _ in range(2):
        assert (
            client.post(product_path + "/activate", headers=headers).json()["is_active"]
            is True
        )


def test_foreign_key_and_rollback(
    catalog_schema: None, postgres_engine: Engine
) -> None:
    factory = create_session_factory(postgres_engine)
    with factory() as session:
        category = create_category(session, CategoryCreate(name="Parent"))
        data = ProductCreate.model_validate(product_body(str(category.id)))
        create_product(session, data)
        with pytest.raises(CatalogConflict, match="SKU"):
            create_product(session, data)
        assert not session.in_transaction()
        with pytest.raises(IntegrityError), session.begin():
            session.execute(delete(Category).where(Category.id == category.id))
        with session.begin():
            assert session.scalar(select(Product.sku)) == "EX-1"


def test_concurrent_uniqueness_and_activation(
    catalog_schema: None, postgres_engine: Engine
) -> None:
    factory = create_session_factory(postgres_engine)
    with factory() as session:
        category = create_category(session, CategoryCreate(name="Parent"))
        spare = create_category(session, CategoryCreate(name="Spare"))

    def race(*operations):
        start = Barrier(2)

        def execute(operation):
            start.wait(timeout=10)
            with factory() as session:
                try:
                    operation(session)
                except CatalogConflict:
                    return False
            return True

        with ThreadPoolExecutor(max_workers=2) as workers:
            return sorted(workers.map(execute, operations))

    data = ProductCreate.model_validate(product_body(str(category.id)))
    assert race(
        lambda session: create_product(session, data),
        lambda session: create_product(session, data),
    ) == [False, True]
    other = ProductCreate.model_validate(product_body(str(spare.id), sku="OTHER"))
    assert race(
        lambda session: create_product(session, other),
        lambda session: update_category(
            session, spare.id, CategoryUpdate(is_active=False)
        ),
    ) == [False, True]
    with factory() as session:
        saved = session.get(Category, spare.id)
        assigned = session.scalar(
            select(Product).where(Product.category_id == spare.id)
        )
        assert saved.is_active is (assigned is not None)
