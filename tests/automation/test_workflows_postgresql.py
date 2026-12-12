"""Exercise the automation router over fictional business records."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from hmac import new
from json import dumps
from secrets import token_urlsafe
from uuid import uuid4

import pytest

from inventra_ai.automation.workflows import WORKFLOWS
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client
from tests.test_inventory_postgresql import batch, posting, view
from tests.test_orders_postgresql import action, exercise_orders, order, resource
from tests.test_supplier_postgresql import ROOT, create

pytestmark = pytest.mark.postgresql


def test_admin_workflows_and_business_boundaries(client, monkeypatch):
    monkeypatch.setenv("INVENTRA_AUTOMATION_ENABLED", "true")
    monkeypatch.setenv("INVENTRA_AUTOMATION_EXECUTIVE_AGENT_REVIEW", "true")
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
    assert downloaded.json()["advisory_review"]["agent_run_id"]
    assert downloaded.json()["pending_recommendations"] >= 1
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


def test_service_and_webhook_http_scope(client, monkeypatch):
    monkeypatch.setenv("INVENTRA_AUTOMATION_ENABLED", "true")
    secret = token_urlsafe(32)
    signing_key = token_urlsafe(32)
    monkeypatch.setenv(
        "INVENTRA_AUTOMATION_CREDENTIALS",
        dumps(
            {
                "test": {
                    "identity": "fictional-scheduler",
                    "secret_digest": sha256(secret.encode()).hexdigest(),
                    "scopes": ["operational"],
                    "permissions": ["automation:WF-001:run"],
                    "expires_at": (
                        datetime.now(UTC) + timedelta(minutes=5)
                    ).isoformat(),
                }
            }
        ),
    )
    monkeypatch.setenv("INVENTRA_AUTOMATION_WEBHOOK_SECRET", signing_key)
    base = ROOT + "/automation"
    assert client.patch(base + "/workflows/WF-001", json={"enabled": True}).is_success
    key = uuid4().hex
    service_headers = {
        "Authorization": f"Bearer test.{secret}",
        "Idempotency-Key": key,
    }
    path = base + "/service/workflows/WF-001/run"
    assert (
        client.post(
            path, json={"source": "synthetic"}, headers=service_headers
        ).status_code
        == 403
    )
    assert client.get(base + "/workflows", headers=service_headers).status_code == 401
    result = client.post(path, json={"source": "operational"}, headers=service_headers)
    assert result.is_success, result.text
    item = result.json()
    assert item["actor"] == "service:fictional-scheduler"
    assert item["status"] == "COMPLETED"
    path = base + f"/service/runs/{item['id']}?workflow_id=WF-001&source=operational"
    assert client.get(path, headers=service_headers).json()["id"] == item["id"]

    body = b'{"source":"operational"}'
    timestamp = str(int(datetime.now(UTC).timestamp()))
    signature = new(
        signing_key.encode(), f"WF-001.{key}.{timestamp}.".encode() + body, sha256
    ).hexdigest()
    headers = {
        **service_headers,
        "X-Event-Id": key,
        "X-Timestamp": timestamp,
        "X-Signature": f"sha256={signature}",
    }
    webhook = base + "/webhooks/WF-001"
    assert client.post(webhook, content=body + b" ", headers=headers).status_code == 401
    accepted = client.post(webhook, content=body, headers=headers)
    assert accepted.is_success, accepted.text
    assert accepted.json()["trigger"] == "webhook"
    assert client.post(webhook, content=body, headers=headers).status_code == 409


def test_automation_incremental_pipeline(
    client, postgres_settings, tmp_path, monkeypatch
):
    monkeypatch.setenv("INVENTRA_AUTOMATION_ENABLED", "true")
    monkeypatch.setenv(
        "INVENTRA_AUTOMATION_PIPELINE_SOURCE_URL",
        postgres_settings.database_url.get_secret_value(),
    )
    profile = tmp_path / "pipeline.toml"
    artifact_root = (tmp_path / "artifacts").as_posix()
    profile.write_text(f'artifact_root = "{artifact_root}"\n', encoding="utf-8")
    monkeypatch.setenv("INVENTRA_AUTOMATION_PIPELINE_CONFIG_PATH", str(profile))
    exercise_orders(client)
    path = ROOT + "/automation/workflows/WF-006"
    assert client.patch(path, json={"enabled": True}).is_success
    payload = {"source": "operational"}
    headers = {"Idempotency-Key": uuid4().hex}
    response = client.post(path + "/run", json=payload, headers=headers)
    assert response.is_success, response.text
    row = response.json()
    assert row["status"] == "COMPLETED", row
    assert row["result"]["analytical_counts"]["fact_stock_movements"] == 4
    assert len(row["result"]["dataset_versions"]) == 4
    replay = client.post(path + "/run", json=payload, headers=headers)
    assert replay.json()["id"] == row["id"]
    metadata = view(client, "/data-engineering/runs/" + row["result"]["run_id"])
    assert metadata["status"] == "SUCCESS"
    monkeypatch.setenv("INVENTRA_AUTOMATION_PIPELINE_SYNTHETIC_FIXTURE", "true")
    isolated = client.post(
        path + "/run",
        json={"source": "synthetic"},
        headers={"Idempotency-Key": uuid4().hex},
    ).json()
    assert isolated["status"] == "COMPLETED", isolated
    assert {
        version["source_type"] for version in isolated["result"]["dataset_versions"]
    } == {
        "SYNTHETIC",
    }
