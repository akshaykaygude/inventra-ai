"""Order lifecycle, reporting and whole-document inventory posting."""

from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from inventra_ai.core.security import create_access_token
from inventra_ai.db.session import create_session_factory
from inventra_ai.models import Admin, GoodsReceipt, SalesDispatch
from inventra_ai.repositories.inventory_balance import ledger_differences
from inventra_ai.repositories.orders import PURCHASE, SALES
from inventra_ai.schemas.goods_receipt import GoodsReceiptCreate
from inventra_ai.schemas.sales_dispatch import SalesDispatchCreate
from inventra_ai.services.expiry import business_date
from inventra_ai.services.order_posting import post_order
from inventra_ai.services.orders import transition_order
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client
from tests.test_batches_postgresql import product
from tests.test_inventory_postgresql import _concurrently, posting, storage, view
from tests.test_supplier_postgresql import ROOT, create
from tests.test_supplier_schemas import SUPPLIER, TERMS

pytestmark = pytest.mark.postgresql
REASON = {"reason": "Fictional order review"}


def customer(api, code="CUSTOMER-A"):
    return create(
        api,
        "/customers",
        {
            "code": code,
            "name": "Fictional Customer",
            "customer_type": "BUSINESS",
            "email": "contact@example.com",
            "phone": "00123",
            "postal_code": "000001",
        },
    )


def order(api, kind, party_id, warehouse_id, *, currency="INR"):
    po = kind == "purchase"
    path = f"/{kind}-orders"
    data = create(
        api,
        path,
        {
            "supplier_id" if po else "customer_id": party_id,
            "warehouse_id": warehouse_id,
            "order_date": "2024-02-29",
            "currency": currency,
            "expected_delivery_date" if po else "expected_dispatch_date": "2099-01-01",
        },
    )
    return data, path + "/" + data["id"]


def resource(api, *, sku="ORDER", tracked=True):
    supplier = create(api, "/suppliers", SUPPLIER)
    product_id = product(api, sku, tracked=tracked)["id"]
    mapping = create(
        api,
        f"/suppliers/{supplier['id']}/products",
        TERMS
        | {
            "product_id": product_id,
            "purchase_price": "50",
            "minimum_order_quantity": "10",
        },
    )
    warehouse, _, bin_id = storage(api, sku)
    return supplier["id"], product_id, mapping["id"], warehouse, bin_id


def action(api, path, name, status=200):
    response = api.post(ROOT + path + "/" + name, json=REASON)
    assert response.status_code == status, response.text
    return response.json()


def post_document(api, path, items, *, key=None, status=201, **extra):
    response = api.post(
        ROOT + path,
        json={"items": items} | extra,
        headers={"Idempotency-Key": key or uuid4().hex},
    )
    assert response.status_code == status, response.text
    return response.json()


def physical(api, product_id):
    rows = view(api, "/inventory/summary", product_id=product_id)["items"]
    return rows[0]["physical_quantity"] if rows else "0.000"


def test_order_workflow_and_reports(client, postgres_engine):
    exercise_orders(client)
    with create_session_factory(postgres_engine)() as session:
        assert ledger_differences(session) == []


def exercise_orders(api):
    supplier, item, mapping, warehouse, bin_id = resource(api)
    buyer = customer(api)
    customer_id = buyer["id"]
    assert buyer["phone"] == "00123" and buyer["postal_code"] == "000001"
    assert view(api, "/customers/code/customer-a") == buyer
    assert (
        api.post(
            ROOT + "/customers",
            json={
                "code": "customer-a",
                "name": "Duplicate",
                "customer_type": "INDIVIDUAL",
            },
        ).status_code
        == 409
    )
    changed = api.patch(
        ROOT + f"/customers/{customer_id}", json={"city": "Pune", "email": None}
    )
    assert changed.status_code == 200 and changed.json()["email"] is None

    po, po_path = order(api, "purchase", supplier, warehouse)
    assert po["status"] == "DRAFT" and po["order_total"] == "0.00"
    action(api, po_path, "confirm", 409)
    create_data = {
        "product_id": item,
        "supplier_product_id": mapping,
        "ordered_quantity": "100",
    }
    line = create(api, po_path + "/items", create_data)
    assert line["unit_purchase_price"] == "50.00"
    assert api.post(ROOT + po_path + "/items", json=create_data).status_code == 409
    assert (
        api.patch(
            ROOT + po_path, json={"expected_delivery_date": "2024-02-28"}
        ).status_code
        == 422
    )
    assert (
        api.patch(ROOT + po_path, json={"notes": "Fictional terms"}).status_code == 200
    )
    edited = api.patch(
        ROOT + po_path + f"/items/{line['id']}", json={"ordered_quantity": "100"}
    )
    assert edited.status_code == 200
    assert physical(api, item) == "0.000"
    confirmed = action(api, po_path, "confirm")
    assert (confirmed["status"], confirmed["order_total"]) == ("CONFIRMED", "5000.00")
    assert physical(api, item) == "0.000"
    assert (
        api.patch(
            ROOT + f"/products/{item}", json={"unit_of_measure": "kg"}
        ).status_code
        == 409
    )
    assert (
        api.post(ROOT + f"/supplier-products/{mapping}/deactivate").status_code == 409
    )
    assert api.post(ROOT + f"/suppliers/{supplier}/deactivate").status_code == 409
    assert api.post(ROOT + f"/warehouses/{warehouse}/deactivate").status_code == 409
    assert (
        api.patch(
            ROOT + f"/supplier-products/{mapping}", json={"purchase_price": "55"}
        ).status_code
        == 200
    )

    receipt_fields = {"purchase_order_item_id": line["id"], "storage_bin_id": bin_id}
    receipts = po_path + "/receipts"
    post_document(
        api, receipts, [receipt_fields | {"received_quantity": 101}], status=409
    )
    first = post_document(
        api,
        receipts,
        [
            receipt_fields
            | {
                "received_quantity": "60",
                "new_batch": {"batch_number": "LATE", "expiry_date": "2099-02-01"},
            }
        ],
        key="first-receipt",
        supplier_delivery_reference="FICT-1",
    )
    assert physical(api, item) == "60.000"
    assert view(api, po_path)["status"] == "PARTIALLY_RECEIVED"
    equivalent = post_document(
        api,
        receipts,
        [
            receipt_fields
            | {
                "received_quantity": 60,
                "new_batch": {"batch_number": "late", "expiry_date": "2099-02-01"},
            }
        ],
        key="first-receipt",
        supplier_delivery_reference="FICT-1",
        status=200,
    )
    assert equivalent == first
    post_document(
        api,
        receipts,
        [
            receipt_fields
            | {
                "received_quantity": 59,
                "batch_id": first["items"][0]["batch_id"],
            }
        ],
        key="first-receipt",
        status=409,
    )
    action(api, po_path, "cancel", 409)
    assert view(api, "/reports/procurement/open-orders", product_id=item)["total"] == 1
    other = post_document(
        api,
        receipts,
        [
            receipt_fields
            | {
                "received_quantity": "40",
                "new_batch": {"batch_number": "EARLY", "expiry_date": "2099-01-01"},
            }
        ],
    )
    assert view(api, po_path)["status"] == "RECEIVED"
    assert view(api, po_path)["items"][0]["received_quantity"] == "100.000"
    assert view(api, po_path)["order_total"] == "5000.00"
    assert physical(api, item) == "100.000"
    assert view(api, receipts)["total"] == 2
    assert view(api, f"/goods-receipts/{first['id']}") == first
    assert (
        view(api, "/goods-receipts", purchase_order_id=po["id"], page_size=1)[
            "total_pages"
        ]
        == 2
    )

    so, so_path = order(api, "sales", customer_id, warehouse)
    sales_line = create(
        api,
        so_path + "/items",
        {
            "product_id": item,
            "ordered_quantity": "30",
            "unit_selling_price": "80",
        },
    )
    assert action(api, so_path, "confirm")["order_total"] == "2400.00"
    assert physical(api, item) == "100.000"
    assert api.post(ROOT + f"/customers/{customer_id}/deactivate").status_code == 409
    assert (
        api.patch(ROOT + f"/products/{item}", json={"selling_price": "85"}).status_code
        == 200
    )
    dispatches = so_path + "/dispatches"
    dispatch_line = {"sales_order_item_id": sales_line["id"]}
    post_document(
        api, dispatches, [dispatch_line | {"dispatched_quantity": "31"}], status=409
    )
    dispatch = post_document(
        api,
        dispatches,
        [dispatch_line | {"dispatched_quantity": "20"}],
        key="first-dispatch",
    )
    assert physical(api, item) == "80.000"
    assert view(api, so_path)["status"] == "PARTIALLY_FULFILLED"
    assert (
        view(api, "/reports/sales/open-orders", customer_id=customer_id)["total"] == 1
    )
    assert (
        post_document(
            api,
            dispatches,
            [dispatch_line | {"dispatched_quantity": 20}],
            key="first-dispatch",
            status=200,
        )
        == dispatch
    )
    transaction = dispatch["items"][0]["stock_transaction_id"]
    movements = view(api, f"/stock-transactions/{transaction}/movements")["items"]
    assert movements[0]["batch_id"] == other["items"][0]["batch_id"]
    assert view(api, f"/sales-dispatches/{dispatch['id']}") == dispatch
    post_document(api, dispatches, [dispatch_line | {"dispatched_quantity": "10"}])
    final = view(api, so_path)
    assert (final["status"], final["gross_fulfilled_value"]) == ("FULFILLED", "2400.00")
    assert final["items"][0]["fulfilled_quantity"] == "30.000"
    assert physical(api, item) == "70.000"
    assert (
        view(api, "/reports/sales/open-orders", customer_id=customer_id)["total"] == 0
    )
    assert api.post(ROOT + f"/customers/{customer_id}/deactivate").status_code == 200
    assert api.post(ROOT + f"/customers/{customer_id}/activate").status_code == 200
    assert view(api, "/sales-dispatches", sales_order_id=so["id"])["total"] == 2

    for path, statuses in (
        (po_path, ["DRAFT", "CONFIRMED", "PARTIALLY_RECEIVED", "RECEIVED"]),
        (so_path, ["DRAFT", "CONFIRMED", "PARTIALLY_FULFILLED", "FULFILLED"]),
    ):
        assert [
            row["new_status"] for row in view(api, path + "/events")["items"]
        ] == statuses
    procurement = view(api, "/reports/procurement/summary", supplier_id=supplier)[
        "items"
    ][0]
    assert (
        procurement["ordered_quantity"],
        procurement["posted_quantity"],
        procurement["ordered_value"],
        procurement["outstanding_quantity"],
    ) == (
        "100.000",
        "100.000",
        "5000.00",
        "0.000",
    )
    vendor = view(api, "/reports/procurement/supplier-performance", product_id=item)[
        "items"
    ][0]
    assert (
        vendor["receipt_count"],
        vendor["on_time_rate"],
        vendor["mean_lead_days"],
    ) == (
        2,
        "100.00",
        "0.00",
    )
    sales = view(api, "/reports/sales/summary", product_id=item)["items"][0]
    assert (
        sales["ordered_quantity"],
        sales["posted_quantity"],
        sales["posted_value"],
        sales["completion_rate"],
    ) == ("30.000", "30.000", "2400.00", "100.00")
    assert view(api, "/reports/sales/product-performance", currency="USD")["total"] == 0
    today = business_date("Asia/Kolkata").isoformat()
    demand = view(api, "/reports/sales/daily-demand", date_from=today, date_to=today)[
        "items"
    ][0]
    assert demand["ordered_quantity"] == "30.000"
    assert demand["demand_date"] == today

    _, insufficient_path = order(api, "sales", customer_id, warehouse)
    insufficient = create(
        api,
        insufficient_path + "/items",
        {
            "product_id": item,
            "ordered_quantity": "71",
            "unit_selling_price": "80",
        },
    )
    action(api, insufficient_path, "confirm")
    post_document(
        api,
        insufficient_path + "/dispatches",
        [
            {
                "sales_order_item_id": insufficient["id"],
                "dispatched_quantity": "71",
            }
        ],
        status=409,
    )
    assert physical(api, item) == "70.000"
    assert action(api, insufficient_path, "cancel")["status"] == "CANCELLED"


def test_draft_rules_minimums_and_partial_closure(client, postgres_engine):
    supplier, item, mapping, warehouse, bin_id = resource(
        client, sku="DRAFT", tracked=False
    )
    _, po = order(client, "purchase", supplier, warehouse)
    item_data = {
        "product_id": item,
        "supplier_product_id": mapping,
        "ordered_quantity": 5,
    }
    wrong = product(client, "OTHER-ORDER", tracked=False)["id"]
    assert (
        client.post(
            ROOT + po + "/items", json=item_data | {"product_id": wrong}
        ).status_code
        == 422
    )
    line = create(client, po + "/items", item_data)
    action(client, po, "confirm", 409)
    assert client.delete(ROOT + po + f"/items/{line['id']}").status_code == 204
    item_data["ordered_quantity"] = 12
    line = create(client, po + "/items", item_data | {"unit_purchase_price": "49"})
    action(client, po, "confirm")
    assert client.delete(ROOT + po + f"/items/{line['id']}").status_code == 409
    _, _, other_bin = storage(client, "OTHER-BIN")
    data = {
        "purchase_order_item_id": line["id"],
        "received_quantity": 2,
        "storage_bin_id": bin_id,
    }
    post_document(
        client, po + "/receipts", [data | {"storage_bin_id": other_bin}], status=422
    )
    post_document(client, po + "/receipts", [data])
    assert action(client, po, "close")["status"] == "CLOSED"
    post_document(client, po + "/receipts", [data], status=409)
    assert view(client, po)["order_total"] == "588.00"

    cust = customer(client)["id"]
    _, so = order(client, "sales", cust, warehouse)
    line = create(client, so + "/items", {"product_id": item, "ordered_quantity": 2})
    assert (
        client.patch(
            ROOT + so + f"/items/{line['id']}", json={"ordered_quantity": 3}
        ).status_code
        == 200
    )
    action(client, so, "confirm")
    post_document(
        client,
        so + "/dispatches",
        [{"sales_order_item_id": line["id"], "dispatched_quantity": 1}],
    )
    assert action(client, so, "close")["status"] == "CLOSED"
    assert physical(client, item) == "1.000"
    with create_session_factory(postgres_engine)() as session:
        assert ledger_differences(session) == []


def test_multi_line_atomicity_and_fifo(client, postgres_engine):
    supplier, item, mapping, warehouse, bin_id = resource(
        client, sku="ATOMIC", tracked=False
    )
    other = product(client, "ATOMIC-OTHER", tracked=False)["id"]
    other_mapping = create(
        client, f"/suppliers/{supplier}/products", TERMS | {"product_id": other}
    )["id"]
    _, po = order(client, "purchase", supplier, warehouse)
    purchase_items = [
        create(
            client,
            po + "/items",
            {"product_id": pid, "supplier_product_id": mid, "ordered_quantity": 20},
        )
        for pid, mid in [(item, mapping), (other, other_mapping)]
    ]
    action(client, po, "confirm")
    lines = [
        {
            "purchase_order_item_id": row["id"],
            "received_quantity": qty,
            "storage_bin_id": bin_id,
        }
        for row, qty in zip(purchase_items, (10, 21), strict=True)
    ]
    post_document(client, po + "/receipts", lines, status=409, key="failed-then-retry")
    assert physical(client, item) == "0.000"
    assert view(client, po + "/receipts")["total"] == 0
    assert view(client, "/stock-transactions", product_id=item)["total"] == 0
    assert all(row["received_quantity"] == "0.000" for row in view(client, po)["items"])
    lines[1]["received_quantity"] = 5
    post_document(client, po + "/receipts", lines, key="failed-then-retry")
    earlier = view(client, "/stock-movements", product_id=item)["items"][0]
    _, _, second_bin = storage(client, "ATOMIC-SECOND", warehouse=warehouse)
    posting(
        client, "in", {"product_id": item, "storage_bin_id": second_bin, "quantity": 10}
    )
    cust = customer(client)["id"]
    _, so = order(client, "sales", cust, warehouse)
    sales_items = [
        create(client, so + "/items", {"product_id": pid, "ordered_quantity": 20})
        for pid in (item, other)
    ]
    action(client, so, "confirm")
    dispatch = [
        {"sales_order_item_id": row["id"], "dispatched_quantity": qty}
        for row, qty in zip(sales_items, (8, 6), strict=True)
    ]
    post_document(client, so + "/dispatches", dispatch, status=409)
    assert physical(client, item) == "20.000" and physical(client, other) == "5.000"
    assert view(client, so + "/dispatches")["total"] == 0
    dispatch[1]["dispatched_quantity"] = 2
    result = post_document(client, so + "/dispatches", dispatch)
    transaction = next(
        row["stock_transaction_id"]
        for row in result["items"]
        if row["product_id"] == item
    )
    movement = view(client, f"/stock-transactions/{transaction}/movements")["items"][0]
    assert movement["storage_bin_id"] == earlier["storage_bin_id"] == bin_id
    with create_session_factory(postgres_engine)() as session:
        assert ledger_differences(session) == []


def test_concurrent_receipts_dispatches_and_cancellation(client, postgres_engine):
    supplier, item, mapping, warehouse, bin_id = resource(
        client, sku="RACE-ORDER", tracked=False
    )
    purchase, po = order(client, "purchase", supplier, warehouse)
    line = create(
        client,
        po + "/items",
        {
            "product_id": item,
            "supplier_product_id": mapping,
            "ordered_quantity": 20,
        },
    )
    action(client, po, "confirm")
    admin = UUID(view(client, "/auth/me")["id"])
    today = date(2024, 2, 29)
    factory = create_session_factory(postgres_engine)
    purchase_id = UUID(purchase["id"])
    receipt = GoodsReceiptCreate(
        items=[
            {
                "purchase_order_item_id": line["id"],
                "received_quantity": 15,
                "storage_bin_id": bin_id,
            }
        ]
    )

    def receive(session, key="same"):
        return post_order(session, PURCHASE, purchase_id, admin, key, receipt, today)

    duplicate = _concurrently(factory, receive, receive)
    assert {entry[1] for entry in duplicate} == {True, False}
    assert duplicate[0][0].id == duplicate[1][0].id
    assert _concurrently(
        factory, lambda s: receive(s, "x"), lambda s: receive(s, "y")
    ) == [
        None,
        None,
    ]
    assert physical(client, item) == "15.000"
    cust = customer(client)["id"]
    sales, so = order(client, "sales", cust, warehouse)
    sales_id = UUID(sales["id"])
    line = create(client, so + "/items", {"product_id": item, "ordered_quantity": 15})
    action(client, so, "confirm")
    dispatch = SalesDispatchCreate(
        items=[{"sales_order_item_id": line["id"], "dispatched_quantity": 10}]
    )

    def fulfill(session, key):
        return post_order(session, SALES, sales_id, admin, key, dispatch, today)

    def cancel(session):
        return transition_order(
            session, SALES, sales_id, admin, "cancel", "Race cancellation", today
        )

    results = _concurrently(factory, lambda s: fulfill(s, "d"), cancel)
    assert sum(result is not None for result in results) == 1
    if results[0] is not None:
        assert physical(client, item) == "5.000"
        assert fulfill_replay(client, so, line["id"], "d") == str(results[0][0].id)
    else:
        assert physical(client, item) == "15.000"
    with factory() as session:
        assert ledger_differences(session) == []


def fulfill_replay(api, sales_path, item_id, key):
    return post_document(
        api,
        sales_path + "/dispatches",
        [
            {
                "sales_order_item_id": item_id,
                "dispatched_quantity": 10,
            }
        ],
        key=key,
        status=200,
    )["id"]


def test_posted_history_immutable_and_auth(client, postgres_engine):
    exercise_orders(client)
    auth = client.headers.pop("Authorization")
    assert client.get(ROOT + "/customers").status_code == 401
    client.headers["Authorization"] = "Bearer invalid"
    assert client.get(ROOT + "/purchase-orders").status_code == 401
    factory = create_session_factory(postgres_engine)
    with factory() as session:
        inactive_id = session.scalar(select(Admin.id).where(~Admin.is_active))
        receipt_id = session.scalars(select(GoodsReceipt.id)).first()
        dispatch_id = session.scalars(select(SalesDispatch.id)).first()
    client.headers["Authorization"] = "Bearer " + create_access_token(
        inactive_id, client.app.state.settings
    )
    assert client.get(ROOT + "/sales-orders").status_code == 403
    client.headers["Authorization"] = auth
    response = client.post(
        ROOT + "/customers",
        json={
            "name": "Example",
            "code": "NEW",
            "customer_type": "BUSINESS",
            "email": "personal-data",
        },
    )
    assert response.status_code == 422 and "personal-data" not in response.text
    for sql, constraint, uid in [
        (
            "UPDATE goods_receipts SET notes='altered' WHERE id=:id",
            "ck_goods_receipts_append_only",
            receipt_id,
        ),
        (
            "DELETE FROM sales_dispatches WHERE id=:id",
            "ck_sales_dispatches_append_only",
            dispatch_id,
        ),
        (
            "DELETE FROM purchase_order_events WHERE id IN "
            "(SELECT id FROM purchase_order_events LIMIT 1)",
            "ck_purchase_order_events_append_only",
            receipt_id,
        ),
    ]:
        with (
            pytest.raises(IntegrityError) as error,
            postgres_engine.begin() as connection,
        ):
            connection.execute(text(sql), {"id": uid})
        assert error.value.orig.diag.constraint_name == constraint
