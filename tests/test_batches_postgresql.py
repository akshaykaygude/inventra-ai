"""Batch, expiry, policy and FEFO workflows on real PostgreSQL."""

from collections.abc import Iterator
from datetime import date
from secrets import token_urlsafe
from urllib.parse import quote
from uuid import UUID, uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from inventra_ai.core.config import Settings
from inventra_ai.core.security import create_access_token, hash_password
from inventra_ai.db.session import create_session_factory
from inventra_ai.main import create_app
from inventra_ai.models import (
    Admin,
    BatchLifecycleEvent,
    ExpiryPolicy,
    Product,
    ProductBatch,
)
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.schemas.expiry import ExpiryPolicyUpdate
from inventra_ai.schemas.product import ProductUpdate
from inventra_ai.services.expiry import put_policy
from inventra_ai.services.product import update_product
from inventra_ai.services.product_batch import transition_batch
from tests.test_supplier_postgresql import ROOT, create, login, race
from tests.test_supplier_schemas import SUPPLIER, TERMS

pytestmark = pytest.mark.postgresql
REFERENCE = {"as_of_date": "2024-02-29"}
REASON = {"reason": "Fictional QA record review"}


@pytest.fixture
def batch_schema(alembic_config) -> Iterator[None]:
    command.upgrade(alembic_config, "head")
    try:
        yield
    finally:
        command.downgrade(alembic_config, "base")


@pytest.fixture
def client(batch_schema, postgres_settings, postgres_engine):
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
        protected = ("/batches", "/expiry/policy", f"/products/{uuid4()}/batches/fefo")
        for path in protected:
            assert api.get(ROOT + path).status_code == 401
        api.headers["Authorization"] = "Bearer invalid"
        for path in protected:
            assert api.get(ROOT + path).status_code == 401
        api.headers["Authorization"] = (
            f"Bearer {create_access_token(inactive_id, settings)}"
        )
        for path in protected:
            assert api.get(ROOT + path).status_code == 403
        login(api, "active@example.com", password)
        yield api


def product(api, sku, *, tracked=True):
    category = create(api, "/categories", {"name": "Fictional Category " + sku})
    return create(
        api,
        "/products",
        {
            "category_id": category["id"],
            "name": "Fictional Item " + sku,
            "sku": sku,
            "unit_of_measure": "each",
            "cost_price": "10.00",
            "selling_price": "20.00",
            "requires_expiry_tracking": tracked,
        },
    )


def batches(product_id):
    return f"/products/{product_id}/batches"


def batch_path(row):
    return ROOT + f"/batches/{row['id']}"


def test_batch_traceability_and_audit(client):
    exercise_lifecycle(client)


def exercise_lifecycle(api):
    a = product(api, "LOT-A")
    b = product(api, "LOT-B", tracked=False)
    supplier = create(api, "/suppliers", SUPPLIER)
    mapping = create(
        api,
        f"/suppliers/{supplier['id']}/products",
        TERMS | {"product_id": a["id"]},
    )
    pa, pb = batches(a["id"]), batches(b["id"])
    mapped_id = mapping["id"]
    payload = {
        "batch_number": "  000-a/%  ",
        "supplier_batch_number": "000-B/ab",
        "supplier_product_id": mapped_id,
        "expiry_date": "2099-01-01",
        "manufacturing_date": "2024-01-01",
    }
    assert api.post(ROOT + batches(uuid4()), json=payload).status_code == 404
    assert (
        api.post(
            ROOT + pa, json=payload | {"supplier_product_id": str(uuid4())}
        ).status_code
        == 404
    )
    assert api.post(ROOT + pb, json=payload).status_code == 422
    assert api.post(ROOT + pa, json=payload | {"expiry_date": None}).status_code == 422
    row = create(api, pa, payload)
    path = batch_path(row)
    assert row["batch_number"] == "000-A/%"
    assert row["supplier_batch_number"] == "000-B/ab"
    assert row["supplier_product_id"] == mapped_id
    assert api.get(path).json() == row
    assert api.get(ROOT + pa + "/number/" + quote("000-a/%", safe="")).json() == row
    assert (
        api.post(ROOT + pa, json=payload | {"batch_number": "000-A/%"}).status_code
        == 409
    )
    other = create(api, pb, {"batch_number": row["batch_number"]})
    assert other["expiry_status"] == "NOT_APPLICABLE"
    assert api.patch(path, json={"manufacturing_date": "2099-01-02"}).status_code == 422
    assert api.patch(path, json={"lifecycle_status": "ARCHIVED"}).status_code == 422
    assert (
        api.patch(path, json={"manufacturing_date": None}).json()["manufacturing_date"]
        is None
    )
    assert api.get(ROOT + pa, params={"product_id": b["id"]}).json()["total"] == 0
    assert (
        api.get(ROOT + "/batches", params={"supplier_id": supplier["id"]}).json()[
            "total"
        ]
        == 1
    )

    map_path = ROOT + f"/supplier-products/{mapped_id}"
    supplier_path = ROOT + f"/suppliers/{supplier['id']}"
    product_path = ROOT + f"/products/{a['id']}"
    other_product_path = ROOT + f"/products/{b['id']}"
    assert api.post(map_path + "/deactivate").status_code == 200
    assert api.post(supplier_path + "/deactivate").status_code == 200
    assert (
        api.post(ROOT + pa, json=payload | {"batch_number": "NEW"}).status_code == 409
    )
    assert api.get(path).json()["supplier_product_id"] == mapped_id
    assert api.post(product_path + "/deactivate").status_code == 409
    assert (
        api.patch(
            other_product_path, json={"requires_expiry_tracking": True}
        ).status_code
        == 409
    )

    assert api.post(path + "/quarantine", json={"reason": " "}).status_code == 422
    assert api.post(path + "/release", json=REASON).status_code == 409
    assert (
        api.post(path + "/quarantine", json=REASON).json()["lifecycle_status"]
        == "QUARANTINED"
    )
    assert api.post(product_path + "/deactivate").status_code == 200
    assert (
        api.post(ROOT + pa, json=payload | {"batch_number": "INACTIVE"}).status_code
        == 409
    )
    assert api.post(path + "/release", json=REASON).status_code == 409
    assert api.post(product_path + "/activate").status_code == 200
    assert (
        api.post(path + "/release", json=REASON).json()["lifecycle_status"] == "ACTIVE"
    )
    assert (
        api.post(
            path + "/correct-expiry", json=REASON | {"expiry_date": None}
        ).status_code
        == 422
    )
    corrected = api.post(
        path + "/correct-expiry", json=REASON | {"expiry_date": "2099-01-02"}
    )
    assert (
        corrected.status_code == 200 and corrected.json()["expiry_date"] == "2099-01-02"
    )
    assert (
        api.post(path + "/recall", json=REASON).json()["lifecycle_status"] == "RECALLED"
    )
    assert api.post(path + "/archive", json=REASON).status_code == 409
    assert (
        api.post(
            path + "/correct-expiry", json=REASON | {"expiry_date": "2099-01-03"}
        ).status_code
        == 409
    )
    assert (
        api.post(batch_path(other) + "/archive", json=REASON).json()["lifecycle_status"]
        == "ARCHIVED"
    )
    assert api.post(batch_path(other) + "/release", json=REASON).status_code == 409

    actor = api.get(ROOT + "/auth/me").json()["id"]
    events = api.get(path + "/events").json()
    assert events["total"] == 5
    assert [entry["event_type"] for entry in events["items"]] == [
        "CREATED",
        "TRANSITION",
        "TRANSITION",
        "EXPIRY_CORRECTION",
        "TRANSITION",
    ]
    assert all(entry["changed_by_admin_id"] == actor for entry in events["items"])
    assert events["items"][0]["previous_status"] is None
    correction = events["items"][3]
    assert (
        correction["previous_expiry_date"],
        correction["corrected_expiry_date"],
    ) == (
        "2099-01-01",
        "2099-01-02",
    )
    latest = api.get(
        path + "/events", params={"sort_order": "desc", "page_size": 1}
    ).json()
    assert latest["items"][0]["new_status"] == "RECALLED"
    assert latest["total_pages"] == 5


def test_expiry_summary_policies_and_fefo(client):
    exercise_reporting(client)


def exercise_reporting(api):
    tracked = product(api, "FEFO")
    optional = product(api, "DATED", tracked=False)
    pa, pb = batches(tracked["id"]), batches(optional["id"])
    policy = ROOT + f"/products/{tracked['id']}/expiry-policy"
    default = api.get(policy).json()
    assert (
        default["source"],
        default["near_expiry_days"],
        default["critical_expiry_days"],
    ) == (
        "DEFAULT",
        90,
        30,
    )
    thresholds = {"near_expiry_days": 40, "critical_expiry_days": 10}
    assert (
        api.put(ROOT + "/expiry/policy", json=thresholds).json()["source"] == "GLOBAL"
    )
    assert api.get(policy).json()["source"] == "GLOBAL"
    assert (
        api.put(policy, json=thresholds | {"critical_expiry_days": 41}).status_code
        == 422
    )
    assert (
        api.put(
            policy, json={"near_expiry_days": 20, "critical_expiry_days": 5}
        ).json()["source"]
        == "PRODUCT"
    )

    values = (
        ("EXPIRED", "2000-01-01", None),
        ("TODAY", "2024-02-29", None),
        ("CRITICAL", "2024-03-05", None),
        ("NEAR%LOT", "2024-03-20", "2024-02-01"),
        ("NEAR-TIE", "2024-03-20", None),
        ("VALID", "2024-03-21", None),
        ("QUARANTINED", "2024-03-01", None),
        ("RECALLED", "2024-03-01", None),
        ("ARCHIVED", "2024-03-01", None),
    )
    rows = {}
    for number, expiry, manufacturing in values:
        rows[number] = create(
            api,
            pa,
            {
                "batch_number": number,
                "expiry_date": expiry,
                "manufacturing_date": manufacturing,
            },
        )
    for name, action in (
        ("QUARANTINED", "quarantine"),
        ("RECALLED", "recall"),
        ("ARCHIVED", "archive"),
    ):
        assert (
            api.post(batch_path(rows[name]) + "/" + action, json=REASON).status_code
            == 200
        )
    expired_path = batch_path(rows["EXPIRED"])
    assert api.post(expired_path + "/quarantine", json=REASON).status_code == 200
    assert api.post(expired_path + "/release", json=REASON).status_code == 409
    create(api, pb, {"batch_number": "NON-EXPIRING"})
    other_dated = create(
        api, pb, {"batch_number": "GLOBAL-CLASS", "expiry_date": "2024-03-21"}
    )
    assert (
        api.get(batch_path(other_dated), params=REFERENCE).json()["expiry_status"]
        == "NEAR_EXPIRY"
    )

    summary = api.get(ROOT + "/expiry/summary", params=REFERENCE).json()
    assert summary == {
        "as_of_date": "2024-02-29",
        "total_batches": 11,
        "valid_batches": 1,
        "near_expiry_batches": 3,
        "critical_batches": 5,
        "expired_batches": 1,
        "non_expiring_batches": 1,
        "lifecycle_counts": {
            "ACTIVE": 7,
            "QUARANTINED": 2,
            "RECALLED": 1,
            "ARCHIVED": 1,
        },
    }
    for name, field in (
        ("expired", "expired_batches"),
        ("critical", "critical_batches"),
        ("near-expiry", "near_expiry_batches"),
    ):
        listed = api.get(
            ROOT + "/expiry/" + name, params=REFERENCE | {"page_size": 1}
        ).json()
        assert listed["total"] == listed["total_pages"] == summary[field]
    literal = api.get(
        ROOT + pa,
        params=REFERENCE
        | {
            "search": "%",
            "expiry_status": "NEAR_EXPIRY",
            "page_size": 1,
            "sort_by": "batch_number",
            "expiry_date_from": "2024-03-20",
            "manufacturing_date_to": "2024-02-01",
        },
    ).json()
    assert literal["total"] == 1 and literal["items"][0]["id"] == rows["NEAR%LOT"]["id"]
    assert api.get(ROOT + "/batches", params={"page_size": 101}).status_code == 422
    assert (
        api.get(
            ROOT + "/expiry/summary", params={"as_of_date": "2024-02-30"}
        ).status_code
        == 422
    )
    assert (
        api.get(ROOT + pa, params=REFERENCE | {"batch_number": " today "}).json()[
            "total"
        ]
        == 1
    )
    report = api.get(
        ROOT + "/expiry/summary",
        params=REFERENCE
        | {
            "product_id": tracked["id"],
            "expiry_status": "VALID",
        },
    ).json()
    assert report["total_batches"] == report["valid_batches"] == 1

    result = api.get(ROOT + pa + "/fefo", params=REFERENCE).json()
    assert result["as_of_date"] == "2024-02-29"
    assert [row["batch_number"] for row in result["items"]] == [
        "TODAY",
        "CRITICAL",
        "NEAR%LOT",
        "NEAR-TIE",
        "VALID",
    ]
    assert result["items"][0]["days_until_expiry"] == 0
    assert (
        len(
            api.get(ROOT + pa + "/fefo", params=REFERENCE | {"limit": 1}).json()[
                "items"
            ]
        )
        == 1
    )
    assert api.get(ROOT + pa + "/fefo", params={"limit": 101}).status_code == 422
    assert [
        row["batch_number"]
        for row in api.get(ROOT + pb + "/fefo", params=REFERENCE).json()["items"]
    ] == ["GLOBAL-CLASS"]
    assert (
        api.post(batch_path(other_dated) + "/archive", json=REASON).status_code == 200
    )
    optional_batches = api.get(ROOT + pb, params=REFERENCE).json()["items"]
    non_expiring = next(
        row for row in optional_batches if row["batch_number"] == "NON-EXPIRING"
    )
    assert (
        api.post(batch_path(non_expiring) + "/archive", json=REASON).status_code == 200
    )
    assert api.post(ROOT + f"/products/{optional['id']}/deactivate").status_code == 200
    assert api.get(ROOT + pb + "/fefo", params=REFERENCE).json()["items"] == []
    assert api.delete(policy).status_code == 204
    assert api.get(policy).json()["source"] == "GLOBAL"
    assert (
        api.get(batch_path(rows["VALID"]), params=REFERENCE).json()["expiry_status"]
        == "NEAR_EXPIRY"
    )


def test_concurrent_transitions_policies_and_rollback(client, postgres_engine):
    tracked = product(client, "RACE")
    batch = create(
        client,
        batches(tracked["id"]),
        {"batch_number": "RACE", "expiry_date": "2099-01-01"},
    )
    batch_id = UUID(batch["id"])
    admin_id = UUID(client.get(ROOT + "/auth/me").json()["id"])
    factory = create_session_factory(postgres_engine)

    def quarantine(session):
        return transition_batch(
            session,
            batch_id,
            admin_id,
            BatchStatus.QUARANTINED,
            "Concurrent check",
            date(2024, 2, 29),
        )

    assert race(factory, quarantine, quarantine) == [False, True]
    with factory() as session:
        assert (
            session.get(ProductBatch, batch_id).lifecycle_status
            == BatchStatus.QUARANTINED
        )
        assert (
            session.scalar(select(func.count()).select_from(BatchLifecycleEvent)) == 2
        )
    with pytest.raises(IntegrityError), factory() as session:
        transition_batch(
            session,
            batch_id,
            uuid4(),
            BatchStatus.RECALLED,
            "Invalid actor",
            date(2024, 2, 29),
        )
    with factory() as session:
        assert (
            session.get(ProductBatch, batch_id).lifecycle_status
            == BatchStatus.QUARANTINED
        )
        assert (
            session.scalar(select(func.count()).select_from(BatchLifecycleEvent)) == 2
        )
    product_id = UUID(tracked["id"])

    def release(session):
        return transition_batch(
            session,
            batch_id,
            admin_id,
            BatchStatus.ACTIVE,
            "Concurrent release",
            date(2024, 2, 29),
        )

    def deactivate(session):
        return update_product(session, product_id, ProductUpdate(is_active=False))

    assert race(factory, release, deactivate) == [False, True]
    with factory() as session:
        batch_active = (
            session.get(ProductBatch, batch_id).lifecycle_status == BatchStatus.ACTIVE
        )
        assert session.get(Product, product_id).is_active == batch_active
    for scoped_id in (None, product_id):
        a = ExpiryPolicyUpdate(near_expiry_days=100, critical_expiry_days=30)
        b = ExpiryPolicyUpdate(near_expiry_days=120, critical_expiry_days=40)
        assert race(
            factory,
            lambda s: put_policy(s, scoped_id, a),
            lambda s: put_policy(s, scoped_id, b),
        ) == [True, True]
        with factory() as session:
            policies = session.scalars(
                select(ExpiryPolicy).where(ExpiryPolicy.product_id == scoped_id)
            ).all()
            assert len(policies) == 1
            assert (policies[0].near_expiry_days, policies[0].critical_expiry_days) in {
                (100, 30),
                (120, 40),
            }


def test_postgresql_batch_constraints_and_tiebreakers(client, postgres_engine):
    a = product(client, "DB-A")
    b = product(client, "DB-B")
    supplier = create(client, "/suppliers", SUPPLIER)
    mapping = create(
        client,
        f"/suppliers/{supplier['id']}/products",
        TERMS | {"product_id": a["id"]},
    )
    row = create(
        client,
        batches(a["id"]),
        {
            "batch_number": "DB-A",
            "expiry_date": "2024-03-01",
            "supplier_product_id": mapping["id"],
        },
    )
    event = client.get(batch_path(row) + "/events").json()["items"][0]
    assert (
        client.put(
            ROOT + "/expiry/policy",
            json={
                "near_expiry_days": 90,
                "critical_expiry_days": 30,
            },
        ).status_code
        == 200
    )
    params = {
        "a": a["id"],
        "b": b["id"],
        "map": mapping["id"],
        "batch": row["id"],
        "event": event["id"],
    }
    insert_batch = (
        "INSERT INTO product_batches "
        "(id, product_id, supplier_product_id, batch_number) "
        "VALUES (gen_random_uuid(), {product}, {mapping}, '{number}')"
    )
    invalid_writes = (
        (
            insert_batch.format(product=":b", mapping=":map", number="MISMATCH"),
            "fk_product_batches_supplier_product",
        ),
        (
            insert_batch.format(product=":a", mapping="NULL", number="DB-A"),
            "uq_product_batches_number",
        ),
        (
            insert_batch.format(product=":a", mapping="NULL", number="lower"),
            "ck_product_batches_number",
        ),
        (
            insert_batch.format(
                product="gen_random_uuid()", mapping="NULL", number="ABSENT"
            ),
            "fk_product_batches_product",
        ),
        (
            "UPDATE product_batches SET batch_number='CHANGED' WHERE id=:batch",
            "ck_product_batches_immutable",
        ),
        (
            "UPDATE product_batches SET lifecycle_status='OTHER' WHERE id=:batch",
            "ck_product_batches_status",
        ),
        (
            "UPDATE product_batches SET manufacturing_date='2024-03-02' "
            "WHERE id=:batch",
            "ck_product_batches_dates",
        ),
        ("DELETE FROM product_batches WHERE id=:batch", "ck_product_batches_no_delete"),
        (
            "DELETE FROM batch_lifecycle_events WHERE id=:event",
            "ck_batch_events_append_only",
        ),
        (
            "UPDATE batch_lifecycle_events SET reason='Edited' WHERE id=:event",
            "ck_batch_events_append_only",
        ),
        (
            "INSERT INTO expiry_policies (id) VALUES (gen_random_uuid())",
            "uq_expiry_policies_product",
        ),
        (
            "UPDATE expiry_policies SET near_expiry_days=3651",
            "ck_expiry_policies_thresholds",
        ),
        (
            "UPDATE expiry_policies SET critical_expiry_days=91",
            "ck_expiry_policies_thresholds",
        ),
        (
            "DELETE FROM supplier_products WHERE id=:map",
            "fk_product_batches_supplier_product",
        ),
    )
    for statement, constraint in invalid_writes:
        with (
            pytest.raises(IntegrityError) as error,
            postgres_engine.begin() as connection,
        ):
            connection.execute(text(statement), params)
        assert error.value.orig.diag.constraint_name == constraint

    with postgres_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO product_batches "
                "(id, product_id, batch_number, expiry_date, created_at) VALUES "
                "('00000000-0000-0000-0000-000000000002', :a, "
                "'SECOND', '2024-02-29', '2024-01-01'), "
                "('00000000-0000-0000-0000-000000000001', :a, "
                "'FIRST', '2024-02-29', '2024-01-01'), "
                "('00000000-0000-0000-0000-000000000003', :a, "
                "'THIRD', '2024-02-29', '2024-01-02')"
            ),
            params,
        )
    data = client.get(ROOT + batches(a["id"]) + "/fefo", params=REFERENCE).json()
    assert [item["batch_number"] for item in data["items"]] == [
        "FIRST",
        "SECOND",
        "THIRD",
        "DB-A",
    ]
