"""Concurrent order posting, currency grouping and stock eligibility."""

from datetime import date
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from inventra_ai.db.session import create_session_factory
from inventra_ai.repositories.inventory_balance import ledger_differences
from inventra_ai.repositories.orders import PURCHASE, SALES, by_number
from inventra_ai.schemas.goods_receipt import GoodsReceiptCreate
from inventra_ai.schemas.sales_dispatch import SalesDispatchCreate
from inventra_ai.services.order_posting import post_order
from inventra_ai.services.orders import transition_order
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client
from tests.test_batches_postgresql import product
from tests.test_inventory_postgresql import _concurrently, view
from tests.test_orders_postgresql import (
    action,
    customer,
    order,
    physical,
    post_document,
    resource,
)
from tests.test_supplier_postgresql import ROOT, create

pytestmark = pytest.mark.postgresql


def test_competing_postings_with_distinct_keys(client, postgres_engine):
    supplier, item, mapping, warehouse, bin_id = resource(
        client, sku="CONTENTION", tracked=False
    )
    po, purchase_path = order(client, "purchase", supplier, warehouse)
    row = create(
        client,
        purchase_path + "/items",
        {
            "product_id": item,
            "supplier_product_id": mapping,
            "ordered_quantity": 10,
        },
    )
    action(client, purchase_path, "confirm")
    actor = UUID(view(client, "/auth/me")["id"])
    factory = create_session_factory(postgres_engine)
    as_of = date(2024, 2, 29)
    receipt = GoodsReceiptCreate(
        items=[
            {
                "purchase_order_item_id": row["id"],
                "received_quantity": 10,
                "storage_bin_id": bin_id,
            }
        ]
    )

    def receive(session, key):
        return post_order(session, PURCHASE, UUID(po["id"]), actor, key, receipt, as_of)

    first = _concurrently(
        factory, lambda s: receive(s, "first"), lambda s: receive(s, "second")
    )
    assert sum(result is not None for result in first) == 1
    assert physical(client, item) == "10.000"

    cust = customer(client)["id"]
    sales, sales_path = order(client, "sales", cust, warehouse)
    sale = create(
        client, sales_path + "/items", {"product_id": item, "ordered_quantity": 10}
    )
    action(client, sales_path, "confirm")
    payload = SalesDispatchCreate(
        items=[{"sales_order_item_id": sale["id"], "dispatched_quantity": 10}]
    )

    def fulfill(session, key):
        return post_order(session, SALES, UUID(sales["id"]), actor, key, payload, as_of)

    posted = _concurrently(
        factory, lambda s: fulfill(s, "first"), lambda s: fulfill(s, "second")
    )
    assert sum(result is not None for result in posted) == 1
    assert physical(client, item) == "0.000"
    with factory() as session:
        assert ledger_differences(session) == []
        assert by_number(session, PURCHASE, po["order_number"].lower()).id == UUID(
            po["id"]
        )


def test_receipt_concurrent_with_cancellation(client, postgres_engine):
    supplier, item, mapping, warehouse, bin_id = resource(
        client, sku="CANCEL", tracked=False
    )
    po, path = order(client, "purchase", supplier, warehouse)
    item_row = create(
        client,
        path + "/items",
        {
            "product_id": item,
            "supplier_product_id": mapping,
            "ordered_quantity": 10,
        },
    )
    action(client, path, "confirm")
    actor = UUID(view(client, "/auth/me")["id"])
    as_of = date(2024, 2, 29)
    order_id = UUID(po["id"])
    factory = create_session_factory(postgres_engine)

    def receive(session):
        return post_order(
            session,
            PURCHASE,
            order_id,
            actor,
            "r",
            GoodsReceiptCreate(
                items=[
                    {
                        "purchase_order_item_id": item_row["id"],
                        "received_quantity": 5,
                        "storage_bin_id": bin_id,
                    }
                ]
            ),
            as_of,
        )

    def cancel(session):
        return transition_order(
            session, PURCHASE, order_id, actor, "cancel", "Concurrent cancel", as_of
        )

    posted, cancelled = _concurrently(factory, receive, cancel)
    if cancelled:
        assert posted is None
        assert (view(client, path)["status"], physical(client, item)) == (
            "CANCELLED",
            "0.000",
        )
    else:
        assert posted[1]
        assert (view(client, path)["status"], physical(client, item)) == (
            "PARTIALLY_RECEIVED",
            "5.000",
        )


def test_multiple_batches_blocked_dispatch_and_database_constraints(
    client, postgres_engine
):
    supplier, item, mapping, warehouse, bin_id = resource(client, sku="BLOCKED")
    po, path = order(client, "purchase", supplier, warehouse)
    line = create(
        client,
        path + "/items",
        {
            "product_id": item,
            "supplier_product_id": mapping,
            "ordered_quantity": 10,
        },
    )
    action(client, path, "confirm")
    base = {
        "purchase_order_item_id": line["id"],
        "received_quantity": 5,
        "storage_bin_id": bin_id,
    }
    receipt = post_document(
        client,
        path + "/receipts",
        [
            base | {"new_batch": {"batch_number": "ONE", "expiry_date": "2099-01-01"}},
            base | {"new_batch": {"batch_number": "TWO", "expiry_date": "2099-01-02"}},
        ],
    )
    assert len(receipt["items"]) == 2
    assert (
        action(client, f"/batches/{receipt['items'][0]['batch_id']}", "quarantine")[
            "lifecycle_status"
        ]
        == "QUARANTINED"
    )
    corrected = client.post(
        ROOT + f"/batches/{receipt['items'][1]['batch_id']}/correct-expiry",
        json={
            "reason": "Fictional correction",
            "expiry_date": "2000-01-01",
        },
    )
    assert corrected.status_code == 200
    cust = customer(client)["id"]
    _, so = order(client, "sales", cust, warehouse)
    sales_item = create(
        client, so + "/items", {"product_id": item, "ordered_quantity": 1}
    )
    action(client, so, "confirm")
    post_document(
        client,
        so + "/dispatches",
        [{"sales_order_item_id": sales_item["id"], "dispatched_quantity": 1}],
        status=409,
    )
    assert physical(client, item) == "10.000"
    for statement, constraint, uid in (
        (
            "UPDATE purchase_order_items SET received_quantity=11 WHERE id=:id",
            "ck_purchase_item_quantity",
            line["id"],
        ),
        (
            "UPDATE purchase_orders SET status='FAKE' WHERE id=:id",
            "ck_purchase_order_status",
            po["id"],
        ),
        (
            "UPDATE sales_order_items SET fulfilled_quantity=2 WHERE id=:id",
            "ck_sales_item_quantity",
            sales_item["id"],
        ),
        (
            "UPDATE goods_receipt_items SET received_quantity=1 WHERE id=:id",
            "ck_goods_receipt_items_append_only",
            receipt["items"][0]["id"],
        ),
        (
            "UPDATE purchase_order_items "
            "SET supplier_product_id=gen_random_uuid() WHERE id=:id",
            "fk_purchase_item_mapping",
            line["id"],
        ),
    ):
        with (
            pytest.raises(IntegrityError) as error,
            postgres_engine.begin() as connection,
        ):
            connection.execute(text(statement), {"id": uid})
        assert error.value.orig.diag.constraint_name == constraint


def test_currency_grouping_and_current_default_prices(client):
    supplier, item, mapping, warehouse, _ = resource(
        client, sku="CURRENCY", tracked=False
    )
    _, purchase_path = order(client, "purchase", supplier, warehouse)
    create(
        client,
        purchase_path + "/items",
        {
            "product_id": item,
            "supplier_product_id": mapping,
            "ordered_quantity": 10,
        },
    )
    assert (
        client.patch(
            ROOT + f"/supplier-products/{mapping}", json={"purchase_price": "55"}
        ).status_code
        == 200
    )
    assert action(client, purchase_path, "confirm")["order_total"] == "550.00"
    cust = customer(client)["id"]
    usd_product = product(client, "USD", tracked=False)["id"]
    assert (
        client.patch(
            ROOT + f"/products/{usd_product}", json={"currency": "USD"}
        ).status_code
        == 200
    )
    _, inr = order(client, "sales", cust, warehouse)
    _, usd = order(client, "sales", cust, warehouse, currency="USD")
    usd_payload = {"product_id": usd_product, "ordered_quantity": 2}
    assert client.post(ROOT + inr + "/items", json=usd_payload).status_code == 422
    create(client, inr + "/items", {"product_id": item, "ordered_quantity": 2})
    create(client, usd + "/items", usd_payload)
    assert (
        client.patch(
            ROOT + f"/products/{usd_product}", json={"selling_price": "23"}
        ).status_code
        == 200
    )
    action(client, inr, "confirm")
    assert action(client, usd, "confirm")["order_total"] == "46.00"
    summary = view(client, "/reports/sales/summary", page_size=1)
    assert summary["total"] == summary["total_pages"] == 2
    assert [
        (row["currency"], row["ordered_value"]) for row in summary["currencies"]
    ] == [
        ("INR", "40.00"),
        ("USD", "46.00"),
    ]
    assert view(client, "/reports/sales/summary", currency="USD")["total"] == 1
