import json
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from inventra_ai.core.config import Settings
from inventra_ai.main import create_app


def test_private_services():
    services = yaml.safe_load(Path("compose.yaml").read_text())["services"]
    for service in services.values():
        assert all(port.startswith("127.0.0.1:") for port in service.get("ports", []))
    assert not services["db"].get("ports")
    assert "service_completed_successfully" in str(services["api"]["depends_on"])
    assert "models:/app/artifacts/models:ro" in services["api"]["volumes"]
    assert services["n8n"]["profiles"] == ["automation"]
    root = Path("deployment/monitoring")
    for path in root.rglob("*.y*ml"):
        assert yaml.safe_load(path.read_text())
    dashboards = list(root.glob("grafana/views/*.json"))
    assert len(dashboards) == 6
    for path in dashboards:
        assert json.loads(path.read_text())["panels"]


def test_redaction(monkeypatch, capsys):
    settings = Settings(database_url=None)
    monkeypatch.delenv("INVENTRA_METRICS", raising=False)
    with TestClient(create_app(settings)) as client:
        assert client.get("/metrics").status_code == 404
    monkeypatch.setenv("INVENTRA_METRICS", "1")
    with TestClient(create_app(settings)) as client:
        response = client.get("/never-label-this?token=redacted-test")
        assert response.headers["x-request-id"]
        body = client.get("/metrics").text
        assert "inventra_database_up 0.0" in body
        assert "inventra_http_total" in body
        logs = capsys.readouterr().out
        assert response.headers["x-request-id"] in logs
        for value in ("never-label-this", "redacted-test"):
            assert value not in body + logs
