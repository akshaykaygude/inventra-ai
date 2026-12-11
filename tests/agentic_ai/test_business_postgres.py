"""Fictional operational data through the existing business APIs."""

from decimal import Decimal
from uuid import uuid4

import pytest

from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client
from tests.test_inventory_postgresql import batch, posting, view
from tests.test_orders_postgresql import action, order, resource
from tests.test_supplier_postgresql import ROOT, create

pytestmark = pytest.mark.postgresql


def test_five_business_reviews_with_real_operational_tools(client):
    supplier, product, mapping, warehouse, bin_id = resource(client, sku="AGENT")
    lot = batch(client, product, "ELIGIBLE", "2099-01-01")
    posting(
        client,
        "in",
        {
            "product_id": product,
            "batch_id": lot,
            "storage_bin_id": bin_id,
            "quantity": "20",
        },
    )
    _, purchase = order(client, "purchase", supplier, warehouse)
    create(
        client,
        purchase + "/items",
        {
            "product_id": product,
            "supplier_product_id": mapping,
            "ordered_quantity": "30",
        },
    )
    action(client, purchase, "confirm")
    create(
        client,
        "/reorder-policies",
        {
            "product_id": product,
            "warehouse_id": warehouse,
            "minimum_stock": "10",
            "reorder_point": "50",
            "maximum_stock": "100",
        },
    )

    held_lot = batch(client, product, "HOLD", "2099-02-01")
    posting(
        client,
        "in",
        {
            "product_id": product,
            "batch_id": held_lot,
            "storage_bin_id": bin_id,
            "quantity": "90",
        },
    )
    action(client, f"/batches/{held_lot}", "quarantine")

    def snapshot():
        return (
            view(client, "/inventory/balances", product_id=product),
            view(client, purchase),
            view(client, f"/supplier-products/{mapping}"),
        )

    before = snapshot()
    root = ROOT + "/agents"
    data = {
        "source_type": "OPERATIONAL",
        "entity_id": product,
        "warehouse_id": warehouse,
    }

    def run(workflow):
        response = client.post(
            root + "/runs",
            json={**data, "question": f"Review {workflow}", "workflow": workflow},
            headers={"Idempotency-Key": uuid4().hex},
        )
        assert response.status_code == 200, response.text
        row = response.json()
        assert row["result"]["tool_calls"] <= 12
        return row

    replenishment = run("replenishment")
    assert replenishment["status"] == "WAITING_FOR_APPROVAL", replenishment
    advice = replenishment["result"]["recommendations"]
    assert len(advice) == 1
    assert Decimal(advice[0]["quantity"]) == Decimal(50)
    assert advice[0]["unit"] == "each"
    assert "missing_or_inaccessible_evidence" in replenishment["result"]["errors"]

    expiry = run("expiry_mitigation")
    assert expiry["result"]["routes"] == ["expiry_mitigation"]
    flagged = expiry["result"]["recommendations"][0]["batches"]
    assert flagged[0]["batch_id"] == held_lot
    assert flagged[0]["lifecycle_status"] == "QUARANTINED"
    assert flagged[0]["action"].startswith("Escalate")
    selection = run("supplier_selection")
    assert selection["status"] == "WAITING_FOR_APPROVAL"
    anomaly = run("anomaly_investigation")
    assert anomaly["status"] == "PARTIAL"
    assert "anomaly" in anomaly["result"]["results"]
    assert not anomaly["result"]["recommendations"]
    daily = run("daily_review")
    assert len(daily["result"]["tasks"]) == 8
    assert snapshot() == before

    approval = next(
        row
        for row in view(client, "/agents/approvals", source_type="OPERATIONAL")["items"]
        if row["run_id"] == replenishment["id"]
    )
    decision = client.post(
        f"{root}/approvals/{approval['id']}/approve",
        params={"source_type": "OPERATIONAL"},
        json={"version": approval["version"], "checksum": approval["checksum"]},
    )
    assert decision.status_code == 200, decision.text
    # An independent stock transaction invalidates the checked recommendation.
    posting(
        client,
        "in",
        {
            "product_id": product,
            "batch_id": lot,
            "storage_bin_id": bin_id,
            "quantity": "1",
        },
    )
    changed = snapshot()
    response = client.post(
        f"{root}/runs/{replenishment['id']}/resume",
        params={"source_type": "OPERATIONAL"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["result"]["decision"] == "expired"
    assert snapshot() == changed
