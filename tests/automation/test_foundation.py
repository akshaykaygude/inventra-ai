import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from inventra_ai.automation.auth import authenticate
from inventra_ai.automation.config import AutomationSettings, Credential
from inventra_ai.automation.webhooks import verify
from inventra_ai.automation.workflows import WORKFLOWS

EXPORTS = Path(__file__).resolve().parents[2] / "automation/n8n/workflows"


@pytest.mark.parametrize("workflow_id", WORKFLOWS)
def test_inactive_export(workflow_id):
    workflow = WORKFLOWS[workflow_id]
    (path,) = EXPORTS.glob(f"{workflow_id[-2:]}-*.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["name"].startswith(workflow_id)
    assert data["active"] is False
    assert data["settings"]["timezone"] == "Asia/Kolkata"
    nodes = {node["name"]: node for node in data["nodes"]}
    assert nodes["Schedule Trigger"]["parameters"]["rule"]["interval"] == [
        {"field": "cronExpression", "expression": workflow.schedule}
    ]
    for name in ("Submit manual run", "Submit scheduled run"):
        assert nodes[name]["type"] == "n8n-nodes-base.httpRequest"
        assert workflow_id in nodes[name]["parameters"]["url"]
        assert nodes[name]["parameters"]["genericAuthType"] == "httpHeaderAuth"
        assert "credentials" not in nodes[name]


@pytest.mark.parametrize(
    ("revoked", "expires_in", "source", "workflow_id", "valid"),
    [
        (False, 60, "operational", "WF-001", True),
        (True, 60, "operational", "WF-001", False),
        (False, -60, "operational", "WF-001", False),
        (False, 60, "synthetic", "WF-001", False),
        (False, 60, "operational", "WF-002", False),
    ],
)
def test_scoped_credential(revoked, expires_in, source, workflow_id, valid):
    secret = "fixture-high-entropy-service-secret"
    credential = Credential(
        identity="test",
        secret_digest=SecretStr(hashlib.sha256(secret.encode()).hexdigest()),
        scopes={"operational"},
        permissions={"automation:WF-001:run"},
        expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
        revoked=revoked,
    )
    settings = AutomationSettings(_env_file=None, credentials={"key": credential})
    identity = authenticate(
        f"Bearer key.{secret}", settings, WORKFLOWS[workflow_id], source
    )
    assert identity == ("test" if valid else None)


@pytest.mark.parametrize(
    ("age", "tampered", "valid"),
    [
        (0, False, True),
        (0, True, False),
        (360, False, False),
    ],
)
def test_webhook_signature(age, tampered, valid):
    settings = AutomationSettings(_env_file=None, webhook_secret=SecretStr("test-key"))
    timestamp = str(int(datetime.now(UTC).timestamp()) - age)
    body = b'{"source":"synthetic"}'
    signed = f"WF-001.example.{timestamp}.".encode() + body
    signature = "sha256=" + hmac.new(b"test-key", signed, hashlib.sha256).hexdigest()
    assert (
        verify(
            settings,
            "WF-001",
            "example",
            timestamp,
            signature,
            body + b" " if tampered else body,
        )
        is valid
    )


def test_smtp_requires_explicit_permission_and_allowlisted_destination(monkeypatch):
    from inventra_ai.automation.notifications.providers import Message, SMTPProvider

    def unexpected(*args, **kwargs):
        pytest.fail("Unapproved SMTP connection")

    monkeypatch.setattr("smtplib.SMTP_SSL", unexpected)
    settings = AutomationSettings(_env_file=None)
    message = Message("unknown", "Reminder", "Fictional")
    assert SMTPProvider(settings).deliver(message).status == "DISABLED"
    enabled = settings.model_copy(update={"external_delivery": True})
    assert SMTPProvider(enabled).deliver(message).status == "REJECTED"


def test_report_exports_escape_spreadsheet_formulas():
    from io import BytesIO

    from openpyxl import load_workbook

    from inventra_ai.automation.reports import render

    source = {"example": "=1+1"}
    assert json.loads(render(source, "json")[0]) == source
    assert "'=1+1" in render(source, "csv")[0].decode("utf-8-sig")
    workbook = load_workbook(BytesIO(render(source, "xlsx")[0]))
    assert workbook.active["B2"].value == "'=1+1"
