"""Exercise the automation router over fictional business records."""

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from inventra_ai.automation.workflows import WORKFLOWS
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client
from tests.test_inventory_postgresql import batch, posting, view
from tests.test_orders_postgresql import action, order, resource
from tests.test_supplier_postgresql import ROOT, create

pytestmark = pytest.mark.postgresql


def test_admin_workflows_and_business_boundaries(client, monkeypatch):
    monkeypatch.setenv("INVENTRA_AUTOMATION_ENABLED", "true")
    supplier, product, mapping, warehouse, bin_id = resource(client, sku="AUT")
    lot = batch(client, product, "AVAILABLE", "2099-01-01")
    payload = {
        "product_id": product,
        "batch_id": lot,
        "storage_bin_id": bin_id,
        "quantity": "20",
    }
    posting(client, "in", payload)
    held = batch(client, product, "HELD", "2099-02-01")
    posting(client, "in", {**payload, "batch_id": held, "quantity": "90"})
    action(client, f"/batches/{held}", "quarantine")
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

    def snapshot():
        return (
            view(client, "/inventory/balances", product_id=product),
            view(client, purchase),
            view(client, f"/supplier-products/{mapping}"),
        )

    before = snapshot()
    root = ROOT + "/automation"
    ids = {}
    for identifier in WORKFLOWS:
        path = root + f"/workflows/{identifier}"
        configured = client.patch(path, json={"enabled": True})
        assert configured.status_code == 200, configured.text
        request = {
            "source": "operational",
            "product_id": product,
            "warehouse_id": warehouse,
        }
        headers = {"Idempotency-Key": uuid4().hex}
        response = client.post(path + "/run", json=request, headers=headers)
        assert response.status_code == 200, response.text
        run = response.json()
        assert run["status"] != "FAILED", (identifier, run)
        replay = client.post(path + "/run", json=request, headers=headers).json()
        assert replay["id"] == run["id"]
        ids[identifier] = run
        started = datetime.fromisoformat(run["started_at"])
        finished = datetime.fromisoformat(run["finished_at"])
        elapsed_ms = (finished - started).total_seconds() * 1000
        item_count = len(run["result"].get("items", []))
        print(f"{identifier} {run['status']} {elapsed_ms:.1f}ms items={item_count}")
    low = ids["WF-001"]["result"]["items"][0]
    assert Decimal(str(low["eligible_quantity"])) == 20
    assert Decimal(str(low["blocked_quantity"])) == 90
    assert Decimal(str(low["incoming_quantity"])) == 30
    assert ids["WF-002"]["result"]["items"][0]["batch_id"] == held
    assert ids["WF-003"]["result"]["agent_status"] == "WAITING_FOR_APPROVAL"
    recommendations = view(
        client,
        "/agents/runs/" + ids["WF-003"]["result"]["agent_run_id"],
        source_type="OPERATIONAL",
    )["result"]["recommendations"]
    assert Decimal(recommendations[0]["quantity"]) == 50
    assert ids["WF-005"]["result"]["reason"] == "prediction_subjects_required"
    assert ids["WF-006"]["result"]["reason"] == "approved_pipeline_source_unavailable"
    assert ids["WF-007"]["result"]["reason"] == "prediction_subjects_required"
    report_id = ids["WF-008"]["result"]["report_id"]
    downloaded = client.get(root + f"/reports/{report_id}/download?source=operational")
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.json()["summary_type"] == "deterministic"
    assert ids["WF-009"]["result"]["reason"] == "active_model_unavailable"
    assert ids["WF-010"]["result"]["alerts_due"] >= 1
    inbox = client.get(root + "/notifications?source=operational").json()
    assert len(inbox) >= 3
    path = root + f"/notifications/{inbox[0]['id']}"
    assert client.post(path + "/read?source=synthetic").status_code == 404
    assert client.post(path + "/read?source=operational").json()["read"] is True
    assert client.post(path + "/unread?source=operational").json()["read"] is False
    assert snapshot() == before
    metrics = client.get(root + "/monitoring/summary?source=operational")
    assert metrics.status_code == 200, metrics.text
    assert sum(metrics.json()["runs_by_status"].values()) == 10
