"""Stock posting, allocation, reporting and integrity on disposable PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from inventra_ai.core.security import create_access_token
from inventra_ai.db.session import create_session_factory
from inventra_ai.models import Admin, InventoryBalance, ProductBatch, StockTransaction
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.models.stock_transaction import StockType
from inventra_ai.repositories.inventory_balance import ledger_differences
from inventra_ai.schemas.stock_transaction import (
    StockInRequest,
    StockOutRequest,
    StockTransferRequest,
)
from inventra_ai.schemas.storage_bin import StorageBinUpdate
from inventra_ai.services.catalog import CatalogConflict
from inventra_ai.services.expiry import business_date
from inventra_ai.services.product_batch import transition_batch
from inventra_ai.services.stock_transaction import post
from inventra_ai.services.storage_bin import update_bin
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client
from tests.test_batches_postgresql import product
from tests.test_supplier_postgresql import ROOT, create

pytestmark = pytest.mark.postgresql
REASON = "Fictional inventory reconciliation"


def storage(api, code, *, storage_type="GENERAL", warehouse=None):
    if warehouse is None:
        warehouse = create(
            api,
            "/warehouses",
            {
                "code": code,
                "name": "Test warehouse " + code,
                "address_line_1": "1 Example Road",
                "city": "Pune",
            },
        )["id"]
    zone = create(
        api,
        f"/warehouses/{warehouse}/zones",
        {
            "code": code,
            "name": "Test zone " + code,
            "storage_type": storage_type,
        },
    )["id"]
    bin_id = create(
        api,
        f"/storage-zones/{zone}/bins",
        {
            "code": code,
            "name": "Test bin " + code,
            "aisle": "A",
            "rack": "1",
            "shelf": "2",
        },
    )["id"]
    return warehouse, zone, bin_id


def batch(api, product_id, code, expiry):
    return create(
        api,
        f"/products/{product_id}/batches",
        {
            "batch_number": code,
            "expiry_date": expiry,
        },
    )["id"]


def posting(api, operation, payload, *, status=201, key=None):
    response = api.post(
        ROOT + "/stock-transactions/" + operation,
        json={"reason": REASON} | payload,
        headers={"Idempotency-Key": key or uuid4().hex},
    )
    assert response.status_code == status, response.text
    return response.json()


def view(api, path, **params):
    response = api.get(ROOT + path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_posting_workflow_and_reporting(client, postgres_engine):
    exercise_posting(client)
    with create_session_factory(postgres_engine)() as session:
        assert ledger_differences(session) == []


def exercise_posting(api):
    tracked = product(api, "STOCK")
    product_id = tracked["id"]
    lot = batch(api, product_id, "MAIN", "2099-01-01")
    warehouse, zone, source = storage(api, "S1")
    _, _, destination = storage(api, "S2", warehouse=warehouse)
    receipt = {"product_id": product_id, "batch_id": lot, "storage_bin_id": source}
    first = posting(api, "in", receipt | {"quantity": "100"}, key="main-receipt")
    replay = posting(
        api, "in", receipt | {"quantity": 100}, key="main-receipt", status=200
    )
    assert first == replay
    posting(api, "in", receipt | {"quantity": "99"}, key="main-receipt", status=409)
    posting(api, "in", receipt | {"batch_id": None, "quantity": "1"}, status=422)
    posting(api, "in", receipt | {"quantity": "0.5"}, status=422)
    posting(api, "out", receipt | {"quantity": "101"}, status=409)
    posting(api, "out", receipt | {"quantity": "25"})
    transfer = {
        "product_id": product_id,
        "batch_id": lot,
        "source_bin_id": source,
        "destination_bin_id": destination,
        "quantity": "30",
    }
    posting(api, "transfer", transfer | {"destination_bin_id": source}, status=422)
    posting(api, "transfer", transfer | {"quantity": "76"}, status=409)
    moved = posting(api, "transfer", transfer)
    moves = view(
        api, f"/stock-transactions/{moved['id']}/movements", sort_by="position"
    )["items"]
    assert [
        (
            move["movement_direction"],
            move["quantity"],
            move["quantity_before"],
            move["quantity_after"],
        )
        for move in moves
    ] == [("OUT", "30.000", "75.000", "45.000"), ("IN", "30.000", "0.000", "30.000")]
    posting(
        api,
        "adjustment",
        receipt | {"quantity": "5", "direction": "IN"},
        key="adjustable",
    )
    posting(
        api,
        "adjustment",
        receipt | {"quantity": "5", "direction": "OUT"},
        key="adjustable",
        status=409,
    )
    posting(
        api,
        "adjustment",
        receipt
        | {
            "storage_bin_id": destination,
            "quantity": "10",
            "direction": "OUT",
        },
    )
    posting(
        api, "adjustment", receipt | {"quantity": "51", "direction": "OUT"}, status=409
    )
    rows = view(api, "/inventory/balances", product_id=product_id, page_size=1)
    assert rows["total"] == rows["total_pages"] == 2
    scoped = view(api, f"/inventory/products/{product_id}", search="stock")["items"]
    assert {row["storage_bin_id"]: row["quantity_on_hand"] for row in scoped} == {
        source: "50.000",
        destination: "20.000",
    }
    assert view(api, f"/inventory/warehouses/{warehouse}")["total"] == 2
    assert view(api, f"/inventory/batches/{lot}")["total"] == 2
    assert view(api, f"/inventory/balances/{scoped[0]['id']}") == scoped[0]
    report = view(api, "/inventory/summary", product_id=product_id)["items"][0]
    assert (
        report["physical_quantity"],
        report["eligible_quantity"],
        report["unit_of_measure"],
    ) == (
        "70.000",
        "70.000",
        "each",
    )
    assert view(api, "/stock-transactions", product_id=product_id)["total"] == 5
    assert view(api, "/stock-movements", product_id=product_id)["total"] == 6
    assert view(api, f"/stock-transactions/{first['id']}") == first

    policy_data = {
        "product_id": product_id,
        "warehouse_id": warehouse,
        "minimum_stock": "10",
        "reorder_point": "70",
        "maximum_stock": "125",
    }
    policy = create(api, "/reorder-policies", policy_data)
    assert api.post(ROOT + "/reorder-policies", json=policy_data).status_code == 409
    policy_path = ROOT + f"/reorder-policies/{policy['id']}"
    assert api.patch(policy_path, json={"minimum_stock": "0.5"}).status_code == 422
    assert api.patch(policy_path, json={"reorder_point": "126"}).status_code == 422
    assert api.patch(policy_path, json={"maximum_stock": None}).status_code == 200
    zero_product = product(api, "ZERO", tracked=False)["id"]
    create(api, "/reorder-policies", policy_data | {"product_id": zero_product})
    low = view(api, "/inventory/low-stock", warehouse_id=warehouse)["items"]
    assert {row["product_id"]: row["eligible_quantity"] for row in low} == {
        product_id: "70.000",
        zero_product: "0.000",
    }
    assert next(row for row in low if row["product_id"] == zero_product)["out_of_stock"]
    assert api.post(policy_path + "/deactivate").status_code == 200
    assert view(api, "/inventory/low-stock", product_id=product_id)["total"] == 0
    assert api.post(policy_path + "/activate").status_code == 200

    for path in (
        f"/products/{product_id}/deactivate",
        f"/storage-bins/{source}/deactivate",
        f"/storage-zones/{zone}/deactivate",
        f"/warehouses/{warehouse}/deactivate",
    ):
        assert api.post(ROOT + path).status_code == 409
    assert (
        api.patch(
            ROOT + f"/products/{product_id}", json={"unit_of_measure": "kg"}
        ).status_code
        == 409
    )
    assert (
        api.post(ROOT + f"/batches/{lot}/archive", json={"reason": REASON}).status_code
        == 409
    )
    assert (
        api.post(
            ROOT + f"/batches/{lot}/quarantine", json={"reason": REASON}
        ).status_code
        == 200
    )
    exposure = view(api, "/inventory/expiry-exposure", batch_id=lot)["items"][0]
    assert (exposure["blocked_quantity"], exposure["eligible_quantity"]) == (
        "70.000",
        "0.000",
    )
    posting(api, "out", receipt | {"quantity": "1"}, status=409)
    assert (
        api.post(ROOT + f"/batches/{lot}/recall", json={"reason": REASON}).status_code
        == 200
    )
    assert view(api, "/inventory/low-stock", product_id=product_id)["items"][0][
        "out_of_stock"
    ]
    assert (
        view(api, "/inventory/summary", product_id=product_id)["items"][0][
            "physical_quantity"
        ]
        == "70.000"
    )


def allocation(api, product_id, warehouse_id, quantity):
    response = api.post(
        ROOT + "/inventory/allocation-preview",
        json={
            "product_id": product_id,
            "warehouse_id": warehouse_id,
            "quantity": quantity,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_allocation_and_controlled_workflows(client, postgres_engine):
    exercise_allocation(client)
    with create_session_factory(postgres_engine)() as session:
        assert ledger_differences(session) == []


def exercise_allocation(api):
    first_warehouse, _, a = storage(api, "F1")
    _, _, b = storage(api, "F2", warehouse=first_warehouse)
    second_warehouse, _, c = storage(api, "F3")
    _, _, restricted = storage(
        api, "Q1", storage_type="QUARANTINE", warehouse=first_warehouse
    )
    fifo = product(api, "FIFO", tracked=False)["id"]
    stock = {"product_id": fifo, "quantity": "10"}
    # Create A first, exhaust it, then leave an older receipt in B than in A.
    posting(api, "in", stock | {"storage_bin_id": a})
    posting(api, "out", stock | {"storage_bin_id": a})
    older = posting(api, "in", stock | {"storage_bin_id": b})
    newer = posting(api, "in", stock | {"storage_bin_id": a})
    transfer = stock | {"source_bin_id": b, "destination_bin_id": c, "quantity": "6"}
    posting(api, "transfer", transfer)
    back = transfer | {"source_bin_id": c, "destination_bin_id": b, "quantity": "2"}
    posting(api, "transfer", back)
    old_origin = view(api, f"/stock-transactions/{older['id']}/movements")["items"][0][
        "id"
    ]
    new_origin = view(api, f"/stock-transactions/{newer['id']}/movements")["items"][0][
        "id"
    ]
    preview = allocation(api, fifo, first_warehouse, "8")
    assert [
        (line["origin_movement_id"], line["quantity"]) for line in preview["items"]
    ] == [
        (old_origin, "6.000"),
        (new_origin, "2.000"),
    ]
    assert (
        allocation(api, fifo, second_warehouse, "5")["items"][0]["origin_movement_id"]
        == old_origin
    )
    assert allocation(api, fifo, first_warehouse, "8") == preview
    posting(api, "out", stock | {"warehouse_id": first_warehouse, "quantity": "8"})
    assert (
        allocation(api, fifo, first_warehouse, "1")["items"][0]["origin_movement_id"]
        == new_origin
    )
    assert (
        api.patch(
            ROOT + f"/products/{fifo}", json={"requires_expiry_tracking": True}
        ).status_code
        == 409
    )

    fefo = product(api, "FEFO-STOCK")["id"]
    late = batch(api, fefo, "LATE", "2099-02-01")
    early = batch(api, fefo, "EARLY", "2099-01-01")
    hold = batch(api, fefo, "HOLD", "2098-01-01")
    expired = batch(api, fefo, "EXPIRED", "2000-01-01")
    base = {"product_id": fefo, "storage_bin_id": a, "quantity": "5"}
    posting(api, "in", base | {"batch_id": late})
    posting(api, "in", base | {"batch_id": early, "storage_bin_id": b})
    posting(api, "in", base | {"batch_id": hold})
    posting(api, "in", base | {"batch_id": expired}, status=409)
    assert (
        api.post(
            ROOT + f"/batches/{hold}/quarantine", json={"reason": REASON}
        ).status_code
        == 200
    )
    posting(
        api, "in", base | {"batch_id": hold, "storage_bin_id": restricted}, status=409
    )
    posting(
        api,
        "in",
        base
        | {
            "batch_id": hold,
            "storage_bin_id": restricted,
            "controlled_quarantine": True,
        },
    )
    relocation = {
        "product_id": fefo,
        "batch_id": hold,
        "source_bin_id": a,
        "destination_bin_id": restricted,
        "quantity": "2",
    }
    posting(api, "transfer", relocation, status=409)
    posting(api, "transfer", relocation | {"controlled_relocation": True})
    planned = allocation(api, fefo, first_warehouse, "8")
    assert planned["sufficient"]
    assert [line["batch_id"] for line in planned["items"]] == [early, late]
    assert allocation(api, fefo, first_warehouse, "11")["sufficient"] is False
    posting(
        api,
        "out",
        {"product_id": fefo, "warehouse_id": first_warehouse, "quantity": "11"},
        status=409,
    )
    assert allocation(api, fefo, first_warehouse, "8") == planned
    posting(
        api,
        "out",
        {"product_id": fefo, "warehouse_id": first_warehouse, "quantity": "8"},
    )
    assert (
        api.post(ROOT + f"/batches/{hold}/recall", json={"reason": REASON}).status_code
        == 200
    )
    posting(
        api,
        "adjustment",
        base
        | {
            "batch_id": hold,
            "storage_bin_id": restricted,
            "quantity": "1",
            "direction": "OUT",
        },
    )
    # A corrected date can make existing physical stock expired without removing it.
    correction = api.post(
        ROOT + f"/batches/{late}/correct-expiry",
        json={
            "expiry_date": "2000-01-01",
            "reason": REASON,
        },
    )
    assert correction.status_code == 200
    exposed = view(api, "/inventory/expiry-exposure", batch_id=late)["items"][0]
    assert (exposed["expiry_status"], exposed["blocked_quantity"]) == (
        "EXPIRED",
        "2.000",
    )
    assert allocation(api, fefo, first_warehouse, "1")["items"] == []
    assert api.post(ROOT + f"/storage-bins/{c}/deactivate").status_code == 409


def _concurrently(factory, *operations):
    barrier = Barrier(len(operations))

    def run(operation):
        with factory() as session:
            barrier.wait(timeout=10)
            try:
                return operation(session)
            except CatalogConflict:
                return None

    with ThreadPoolExecutor(max_workers=len(operations)) as pool:
        tasks = [pool.submit(run, op) for op in operations]
        return [task.result(timeout=20) for task in tasks]


def test_concurrent_receipts_issues_transfers_and_deactivation(client, postgres_engine):
    first_warehouse, _, a = storage(client, "R1")
    _, _, b = storage(client, "R2")
    _, _, empty = storage(client, "R3", warehouse=first_warehouse)
    item = UUID(product(client, "STOCK-RACE", tracked=False)["id"])
    admin = UUID(view(client, "/auth/me")["id"])
    factory = create_session_factory(postgres_engine)
    as_of = date(2024, 2, 29)

    def command(kind, key, data):
        return lambda session: post(session, admin, kind, key, data, as_of)

    def receipt(bin_id, quantity):
        return StockInRequest(
            product_id=item, storage_bin_id=bin_id, quantity=quantity, reason=REASON
        )

    first = command(StockType.STOCK_IN, "duplicate", receipt(a, "25"))
    replayed = _concurrently(factory, first, first)
    assert {result[1] for result in replayed} == {True, False}
    assert replayed[0][0].id == replayed[1][0].id
    received = _concurrently(
        factory,
        command(StockType.STOCK_IN, "x", receipt(b, "20")),
        command(StockType.STOCK_IN, "y", receipt(b, "30")),
    )
    assert all(result[1] for result in received)
    issue = StockOutRequest(
        product_id=item, storage_bin_id=b, quantity="40", reason=REASON
    )
    result = _concurrently(
        factory,
        command(StockType.STOCK_OUT, "o1", issue),
        command(StockType.STOCK_OUT, "o2", issue),
    )
    assert sum(result is not None for result in result) == 1

    def transfer(source, destination):
        return StockTransferRequest(
            product_id=item,
            source_bin_id=source,
            destination_bin_id=destination,
            quantity="3",
            reason=REASON,
        )

    moved = _concurrently(
        factory,
        command(StockType.TRANSFER, "ab", transfer(a, b)),
        command(StockType.TRANSFER, "ba", transfer(b, a)),
    )
    assert all(result[1] for result in moved)
    racing = _concurrently(
        factory,
        command(StockType.STOCK_IN, "deactivation-race", receipt(empty, "1")),
        lambda s: update_bin(s, UUID(empty), StorageBinUpdate(is_active=False)),
    )
    assert sum(result is not None for result in racing) == 1
    with factory() as session:
        totals = session.execute(
            select(
                InventoryBalance.storage_bin_id,
                InventoryBalance.quantity_on_hand,
            )
        ).all()
        quantities = dict(totals)
        assert quantities[UUID(a)] == 25 and quantities[UUID(b)] == 10
        assert ledger_differences(session) == []
        count = session.scalar(select(func.count()).select_from(StockTransaction))
        assert count == (7 if racing[0] is not None else 6)


def test_receipt_and_batch_quarantine_serialize(client, postgres_engine):
    _, _, bin_id = storage(client, "RQ")
    product_id = product(client, "QUARANTINE-RACE")["id"]
    batch_id = UUID(batch(client, product_id, "RQ", "2099-01-01"))
    admin_id = UUID(view(client, "/auth/me")["id"])
    as_of = date(2024, 2, 29)
    request = StockInRequest(
        product_id=product_id,
        batch_id=batch_id,
        storage_bin_id=bin_id,
        quantity=1,
        reason=REASON,
    )
    factory = create_session_factory(postgres_engine)

    def receipt(session):
        return post(session, admin_id, StockType.STOCK_IN, "race", request, as_of)

    def quarantine(session):
        return transition_batch(
            session,
            batch_id,
            admin_id,
            BatchStatus.QUARANTINED,
            REASON,
            as_of,
        )

    received, changed = _concurrently(factory, receipt, quarantine)
    assert changed.lifecycle_status == BatchStatus.QUARANTINED
    with factory() as session:
        assert (
            session.get(ProductBatch, batch_id).lifecycle_status
            == BatchStatus.QUARANTINED
        )
        assert ledger_differences(session) == []
        quantity = session.scalar(select(func.sum(InventoryBalance.quantity_on_hand)))
        assert quantity == (1 if received else None)
    assert view(client, "/inventory/balances", eligible=True)["total"] == 0


def test_database_constraints_and_failed_transfer_rollback(client, postgres_engine):
    _, _, a = storage(client, "D1")
    _, _, b = storage(client, "D2")
    item = product(client, "DBSTOCK", tracked=False)["id"]
    payload = {"product_id": item, "storage_bin_id": a, "quantity": "1"}
    original = posting(client, "in", payload)
    destination = posting(
        client,
        "in",
        payload
        | {
            "storage_bin_id": b,
            "quantity": "999999999999999",
        },
    )
    posting(
        client,
        "transfer",
        {
            "product_id": item,
            "source_bin_id": a,
            "destination_bin_id": b,
            "quantity": "1",
        },
        status=409,
        key="overflow",
    )
    movement = view(client, f"/stock-transactions/{original['id']}/movements")["items"][
        0
    ]
    balance = movement["inventory_balance_id"]
    other_product = product(client, "OTHER", tracked=False)["id"]
    other_batch = batch(client, other_product, "OTHER", "2099-01-01")
    statements = [
        (
            "UPDATE inventory_balances SET quantity_on_hand=-1 WHERE id=:balance",
            "ck_inventory_balance_quantity",
        ),
        (
            "INSERT INTO inventory_balances (id,product_id,storage_bin_id) "
            "VALUES (gen_random_uuid(),:item,:bin)",
            "uq_inventory_balance_scope",
        ),
        (
            "INSERT INTO inventory_balances (id,product_id,storage_bin_id,batch_id) "
            "VALUES (gen_random_uuid(),:item,:bin,:other_batch)",
            "fk_inventory_balance_batch",
        ),
        (
            "DELETE FROM stock_transactions WHERE id=:transaction",
            "ck_stock_transactions_append_only",
        ),
        (
            "UPDATE stock_movements SET quantity=1 WHERE id=:movement",
            "ck_stock_movements_append_only",
        ),
        (
            "INSERT INTO stock_movements "
            "(id,transaction_id,position,inventory_balance_id,product_id,storage_bin_id,"
            "movement_direction,quantity,quantity_before,quantity_after) "
            "VALUES (gen_random_uuid(),:transaction,2,:balance,:item,:bin,'IN',1,0,2)",
            "ck_stock_movement_arithmetic",
        ),
    ]
    params = {
        "balance": balance,
        "item": item,
        "bin": a,
        "other_batch": other_batch,
        "transaction": original["id"],
        "movement": movement["id"],
    }
    for statement, constraint in statements:
        with (
            pytest.raises(IntegrityError) as error,
            postgres_engine.begin() as connection,
        ):
            connection.execute(text(statement), params)
        assert error.value.orig.diag.constraint_name == constraint
    assert view(client, f"/inventory/balances/{balance}")["quantity_on_hand"] == "1.000"
    assert (
        view(client, f"/stock-transactions/{destination['id']}/movements")["total"] == 1
    )
    assert view(client, "/stock-transactions", product_id=item)["total"] == 2
    with create_session_factory(postgres_engine)() as session:
        assert ledger_differences(session) == []


def test_expiry_exposure_and_unit_grouping(client):
    warehouse, _, bin_id = storage(client, "EXPOSURE")
    units = product(client, "EACH-EXPOSURE")["id"]
    weight = product(client, "KG-EXPOSURE")["id"]
    assert (
        client.patch(
            ROOT + f"/products/{weight}", json={"unit_of_measure": "kg"}
        ).status_code
        == 200
    )
    today = business_date("Asia/Kolkata")
    critical = batch(
        client, units, "CRITICAL", (today + timedelta(days=10)).isoformat()
    )
    near = batch(client, weight, "NEAR", (today + timedelta(days=60)).isoformat())
    posting(
        client,
        "in",
        {
            "product_id": units,
            "batch_id": critical,
            "storage_bin_id": bin_id,
            "quantity": "2",
        },
    )
    posting(
        client,
        "in",
        {
            "product_id": weight,
            "batch_id": near,
            "storage_bin_id": bin_id,
            "quantity": "1.375",
        },
    )
    exposures = view(client, "/inventory/expiry-exposure", warehouse_id=warehouse)
    assert {
        (row["expiry_status"], row["unit_of_measure"], row["physical_quantity"])
        for row in exposures["items"]
    } == {("CRITICAL", "each", "2.000"), ("NEAR_EXPIRY", "kg", "1.375")}
    assert view(client, "/inventory/summary", warehouse_id=warehouse)["total"] == 2
    assert (
        client.put(
            ROOT + f"/products/{weight}/expiry-policy",
            json={
                "critical_expiry_days": 70,
                "near_expiry_days": 90,
            },
        ).status_code
        == 200
    )
    assert (
        view(client, "/inventory/expiry-exposure", batch_id=near)["items"][0][
            "expiry_status"
        ]
        == "CRITICAL"
    )


def test_authorization_and_required_idempotency(client, postgres_engine):
    auth = client.headers.pop("Authorization")
    assert client.get(ROOT + "/inventory/summary").status_code == 401
    client.headers["Authorization"] = "Bearer invalid"
    assert client.get(ROOT + "/stock-movements").status_code == 401
    with create_session_factory(postgres_engine)() as session:
        inactive_id = session.scalar(select(Admin.id).where(~Admin.is_active))
    client.headers["Authorization"] = "Bearer " + create_access_token(
        inactive_id,
        client.app.state.settings,
    )
    assert client.get(ROOT + "/reorder-policies").status_code == 403
    client.headers["Authorization"] = auth
    assert client.get(ROOT + "/stock-transactions").status_code == 200
    assert (
        client.post(
            ROOT + "/stock-transactions/in",
            json={
                "product_id": str(uuid4()),
                "storage_bin_id": str(uuid4()),
                "quantity": 1,
                "reason": REASON,
            },
        ).status_code
        == 422
    )
