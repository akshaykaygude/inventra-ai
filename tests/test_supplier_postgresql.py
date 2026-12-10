"""Supplier API, locking and database invariants on disposable PostgreSQL."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from inventra_ai.core.config import Settings
from inventra_ai.core.security import create_access_token, hash_password
from inventra_ai.db.session import create_session_factory
from inventra_ai.main import create_app
from inventra_ai.models import Admin, Supplier, SupplierContact, SupplierProduct
from inventra_ai.schemas.supplier import SupplierUpdate
from inventra_ai.schemas.supplier_contact import SupplierContactUpdate
from inventra_ai.schemas.supplier_product import SupplierProductUpdate
from inventra_ai.services.catalog import CatalogConflict
from inventra_ai.services.supplier import update_supplier
from inventra_ai.services.supplier_contact import update_contact
from inventra_ai.services.supplier_product import update_mapping
from tests.test_supplier_schemas import SUPPLIER, TERMS

pytestmark = pytest.mark.postgresql
ROOT = "/api/v1"


@pytest.fixture
def supplier_schema(alembic_config) -> Iterator[None]:
    command.upgrade(alembic_config, "head")
    try:
        yield
    finally:
        command.downgrade(alembic_config, "base")


@pytest.fixture
def client(supplier_schema, postgres_settings, postgres_engine):
    settings = Settings(
        database_url=postgres_settings.database_url,
        jwt_secret_key=token_urlsafe(32),
        environment="testing",
    )
    password = token_urlsafe(32)
    inactive_id = uuid4()
    with create_session_factory(postgres_engine).begin() as session:
        for uid, alias, active in (
            (uuid4(), "active", True),
            (inactive_id, "inactive", False),
        ):
            session.add(
                Admin(
                    id=uid,
                    email=f"{alias}@example.com",
                    full_name="Test Admin",
                    password_hash=hash_password(password),
                    is_active=active,
                )
            )
    with TestClient(create_app(settings)) as api:
        assert api.get(ROOT + "/suppliers").status_code == 401
        api.headers["Authorization"] = "Bearer invalid"
        assert api.get(ROOT + "/suppliers").status_code == 401
        api.headers["Authorization"] = (
            f"Bearer {create_access_token(inactive_id, settings)}"
        )
        assert api.get(ROOT + "/suppliers").status_code == 403
        login(api, "active@example.com", password)
        yield api


def login(api, email, password):
    response = api.post(
        ROOT + "/auth/login", data={"username": email, "password": password}
    )
    assert response.status_code == 200, response.status_code
    api.headers["Authorization"] = "Bearer " + response.json()["access_token"]


def create(api, path, body):
    response = api.post(ROOT + path, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def product(api, *, sku="SKU-01", unit="each"):
    category = create(api, "/categories", {"name": f"Category {sku}"})
    return create(
        api,
        "/products",
        {
            "category_id": category["id"],
            "name": f"Product {sku}",
            "sku": sku,
            "unit_of_measure": unit,
            "cost_price": "19.00",
            "selling_price": "20.00",
        },
    )


def test_supplier_http(client):
    exercise_supplier_http(client)


def exercise_supplier_http(api: TestClient | httpx.Client):
    first = create(api, "/suppliers", SUPPLIER | {"gstin": "27ABCDE1234F1Z5"})
    second = create(
        api, "/suppliers", SUPPLIER | {"code": "other", "name": "Other supplier"}
    )
    a = f"/suppliers/{first['id']}"
    b = f"/suppliers/{second['id']}"
    assert api.get(ROOT + a).json() == first
    assert api.get(ROOT + "/suppliers/code/fictional-a").json() == first
    assert (
        api.post(
            ROOT + "/suppliers", json=SUPPLIER | {"code": "FICTIONAL-A"}
        ).status_code
        == 409
    )
    assert api.patch(ROOT + a, json={"country": "US"}).status_code == 422
    changed = api.patch(ROOT + a, json={"country": "US", "gstin": None})
    assert changed.status_code == 200 and changed.json()["gstin"] is None
    listing = api.get(
        ROOT + "/suppliers",
        params={
            "search": "%",
            "city": "pune",
            "country": "us",
            "page_size": 1,
            "sort_by": "name",
            "sort_order": "desc",
        },
    ).json()
    assert listing["total"] == listing["total_pages"] == 1
    assert listing["items"][0]["id"] == first["id"]
    assert api.get(ROOT + "/suppliers", params={"page_size": 101}).status_code == 422

    contact = {"full_name": "Fictional Buyer", "phone": "00123", "is_primary": True}
    assert (
        api.post(ROOT + f"/suppliers/{uuid4()}/contacts", json=contact).status_code
        == 404
    )
    assert (
        api.post(ROOT + a + "/contacts", json={"full_name": "No phone"}).status_code
        == 422
    )
    one = create(api, a + "/contacts", contact)
    two = create(
        api,
        a + "/contacts",
        contact | {"full_name": "Backup Buyer", "is_primary": False},
    )
    create(api, b + "/contacts", contact)
    cx, cy = (ROOT + f"/supplier-contacts/{row['id']}" for row in (one, two))
    assert api.get(cx).json() == one
    assert api.post(cy + "/set-primary").json()["is_primary"]
    assert not api.get(cx).json()["is_primary"]
    assert (
        api.get(ROOT + a + "/contacts", params={"is_primary": True}).json()["total"]
        == 1
    )
    assert api.patch(cy, json={"phone": None}).status_code == 422
    assert api.get(cy).json()["phone"] == "00123"
    assert api.post(ROOT + a + "/deactivate").status_code == 409
    assert not api.post(cy + "/deactivate").json()["is_primary"]
    assert api.post(cy + "/set-primary").status_code == 409
    assert api.post(cx + "/deactivate").status_code == 200

    item = product(api)
    weight = product(api, sku="SKU-02", unit="kg")
    p = f"/products/{item['id']}"
    terms = TERMS | {"product_id": item["id"], "is_preferred": True}
    assert (
        api.post(ROOT + f"/suppliers/{uuid4()}/products", json=terms).status_code == 404
    )
    assert (
        api.post(
            ROOT + a + "/products", json=terms | {"product_id": str(uuid4())}
        ).status_code
        == 404
    )
    assert (
        api.post(
            ROOT + a + "/products", json=terms | {"minimum_order_quantity": "1.5"}
        ).status_code
        == 422
    )
    ma = create(api, a + "/products", terms)
    mb = create(api, b + "/products", terms | {"is_preferred": False})
    mw = create(
        api,
        a + "/products",
        (
            terms
            | {
                "product_id": weight["id"],
                "minimum_order_quantity": "1.125",
            }
        ),
    )
    assert api.post(ROOT + a + "/products", json=terms).status_code == 409
    mx, my, mz = (ROOT + f"/supplier-products/{row['id']}" for row in (ma, mb, mw))
    assert api.get(mx).json() == ma
    assert api.post(my + "/set-preferred").json()["is_preferred"]
    assert not api.get(mx).json()["is_preferred"]
    updated = api.patch(
        my, json={"purchase_price": "13.10", "lead_time_days": 2}
    ).json()
    assert (updated["purchase_price"], updated["lead_time_days"]) == ("13.10", 2)
    assert updated["supplier_sku"] == "000-%/Ac"
    assert (
        updated["product_sku"] == item["sku"]
        and updated["supplier_code"] == second["code"]
    )
    assert api.get(ROOT + p).json()["cost_price"] == "19.00"
    assert api.get(ROOT + p + "/suppliers").json()["total"] == 2
    assert api.get(ROOT + a + "/products").json()["total"] == 2
    assert (
        api.get(ROOT + a + "/products", params={"supplier_id": second["id"]}).json()[
            "total"
        ]
        == 0
    )
    filtered = api.get(
        ROOT + p + "/suppliers",
        params={
            "search": "%",
            "min_purchase_price": "13",
            "max_purchase_price": "14",
            "max_lead_time_days": 2,
            "is_preferred": True,
            "currency": "INR",
        },
    ).json()
    assert filtered["total"] == 1 and filtered["items"][0]["id"] == mb["id"]
    assert (
        api.get(
            ROOT + p + "/suppliers",
            params={
                "min_purchase_price": "14",
                "max_purchase_price": "13",
            },
        ).status_code
        == 422
    )
    assert api.post(ROOT + p + "/deactivate").status_code == 409
    assert api.patch(ROOT + p, json={"is_active": False}).status_code == 409
    assert api.post(ROOT + a + "/deactivate").status_code == 409
    assert (
        api.patch(
            ROOT + f"/products/{weight['id']}", json={"unit_of_measure": "each"}
        ).status_code
        == 409
    )
    for path in (mx, my, mz):
        assert api.post(path + "/deactivate").status_code == 200
    assert api.post(my + "/set-preferred").status_code == 409
    for _ in range(2):
        assert not api.post(ROOT + p + "/deactivate").json()["is_active"]
        assert not api.post(ROOT + a + "/deactivate").json()["is_active"]
    assert api.post(mx + "/activate").status_code == 409
    assert api.post(cx + "/activate").status_code == 409
    assert api.post(ROOT + a + "/contacts", json=contact).status_code == 409
    assert api.post(ROOT + a + "/activate").json()["is_active"]
    assert api.post(mx + "/activate").status_code == 409
    assert api.post(ROOT + p + "/activate").json()["is_active"]
    assert api.post(mx + "/activate").json()["is_active"]


def race(factory, left, right):
    barrier = Barrier(2)

    def run(operation):
        with factory() as session:
            barrier.wait(timeout=10)
            try:
                operation(session)
            except CatalogConflict:
                return False
            return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = [executor.submit(run, operation) for operation in (left, right)]
        return sorted(result.result(timeout=15) for result in results)


def test_concurrent_designations_and_supplier_lifecycle(client, postgres_engine):
    sa = create(client, "/suppliers", SUPPLIER)
    sb = create(client, "/suppliers", SUPPLIER | {"code": "other"})
    supplier_id = UUID(sa["id"])
    contacts = [
        create(
            client,
            f"/suppliers/{sa['id']}/contacts",
            {"full_name": name, "phone": "01"},
        )
        for name in ("Buyer A", "Buyer B")
    ]
    p = product(client)
    mappings = [
        create(
            client, f"/suppliers/{row['id']}/products", TERMS | {"product_id": p["id"]}
        )
        for row in (sa, sb)
    ]
    c1, c2 = (UUID(row["id"]) for row in contacts)
    m1, m2 = (UUID(row["id"]) for row in mappings)
    factory = create_session_factory(postgres_engine)
    primary = SupplierContactUpdate(is_primary=True)
    preferred = SupplierProductUpdate(is_preferred=True)
    assert race(
        factory,
        lambda s: update_contact(s, c1, primary),
        lambda s: update_contact(s, c2, primary),
    ) == [True, True]
    assert race(
        factory,
        lambda s: update_mapping(s, m1, preferred),
        lambda s: update_mapping(s, m2, preferred),
    ) == [True, True]
    with factory() as session:
        assert (
            session.scalar(select(func.count()).where(SupplierContact.is_primary)) == 1
        )
        assert (
            session.scalar(select(func.count()).where(SupplierProduct.is_preferred))
            == 1
        )
    with factory() as session:
        for cid in (c1, c2):
            update_contact(session, cid, SupplierContactUpdate(is_active=False))
        update_mapping(session, m1, SupplierProductUpdate(is_active=False))
    assert race(
        factory,
        lambda s: update_mapping(s, m1, SupplierProductUpdate(is_active=True)),
        lambda s: update_supplier(s, supplier_id, SupplierUpdate(is_active=False)),
    ) == [False, True]
    with factory() as session:
        assert (
            session.get(Supplier, supplier_id).is_active
            == session.get(SupplierProduct, m1).is_active
        )


def test_database_constraints(client, postgres_engine):
    sa = create(client, "/suppliers", SUPPLIER)
    sb = create(client, "/suppliers", SUPPLIER | {"code": "Other"})
    a_id = sa["id"]
    c1 = create(
        client,
        f"/suppliers/{a_id}/contacts",
        {
            "full_name": "Primary",
            "phone": "0123",
            "is_primary": True,
        },
    )
    c2 = create(
        client, f"/suppliers/{a_id}/contacts", {"full_name": "Backup", "phone": "02"}
    )
    p = product(client)
    terms = TERMS | {"product_id": p["id"]}
    first = create(
        client, f"/suppliers/{a_id}/products", terms | {"is_preferred": True}
    )
    second = create(client, f"/suppliers/{sb['id']}/products", terms)
    statements = [
        (
            "UPDATE suppliers SET code='CHANGED' WHERE id=:id",
            a_id,
            "ck_suppliers_immutable",
        ),
        (
            "UPDATE supplier_contacts SET supplier_id=gen_random_uuid() WHERE id=:id",
            c1["id"],
            "ck_supplier_contacts_immutable",
        ),
        (
            "UPDATE supplier_products SET product_id=gen_random_uuid() WHERE id=:id",
            first["id"],
            "ck_supplier_products_immutable",
        ),
        ("DELETE FROM suppliers WHERE id=:id", a_id, "fk_supplier_contacts_supplier"),
        ("DELETE FROM products WHERE id=:id", p["id"], "fk_supplier_products_product"),
        (
            "UPDATE supplier_contacts SET is_primary=true WHERE id=:id",
            c2["id"],
            "uq_supplier_contacts_active_primary",
        ),
        (
            "UPDATE supplier_products SET is_preferred=true WHERE id=:id",
            second["id"],
            "uq_supplier_products_active_preferred",
        ),
        (
            "UPDATE supplier_contacts SET phone=NULL WHERE id=:id",
            c1["id"],
            "ck_supplier_contacts_method",
        ),
        (
            "UPDATE supplier_products SET purchase_price='NaN' WHERE id=:id",
            first["id"],
            "ck_supplier_products_price",
        ),
        (
            "UPDATE supplier_products SET minimum_order_quantity=0 WHERE id=:id",
            first["id"],
            "ck_supplier_products_quantity",
        ),
        (
            "UPDATE supplier_products SET lead_time_days=-1 WHERE id=:id",
            first["id"],
            "ck_supplier_products_lead_time",
        ),
        (
            "INSERT INTO supplier_products (id, supplier_id, product_id, "
            "purchase_price, lead_time_days) "
            "SELECT gen_random_uuid(), supplier_id, product_id, 1, 0 "
            "FROM supplier_products WHERE id=:id",
            first["id"],
            "uq_supplier_products_pair",
        ),
    ]
    for statement, uid, constraint in statements:
        with (
            pytest.raises(IntegrityError) as error,
            postgres_engine.begin() as connection,
        ):
            connection.execute(text(statement), {"id": uid})
        assert error.value.orig.diag.constraint_name == constraint
