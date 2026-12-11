"""Real PostgreSQL checkpoint, approval and API isolation checks."""

from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from inventra_ai.agentic_ai.tools import registry
from inventra_ai.core.security import create_access_token
from inventra_ai.db.session import create_session_factory
from inventra_ai.genai.contracts.types import Evidence
from inventra_ai.main import create_app
from inventra_ai.models import Admin, InventoryBalance, PurchaseOrder, SupplierProduct

pytestmark = pytest.mark.postgresql


def fake_expiry_evidence(context, name):
    return [
        Evidence(
            id=uuid4(),
            kind="analytics",
            source_type=context.request.source_type,
            text="",
            metadata={
                "report": name,
                "structured": {"items": [{"expiry_status": "NEAR_EXPIRY"}]},
            },
        )
    ]


def business_counts(engine):
    with create_session_factory(engine)() as session:
        return [
            session.scalar(select(func.count()).select_from(model))
            for model in (InventoryBalance, PurchaseOrder, SupplierProduct)
        ]


def test_approval_checkpoint_restart_api(
    alembic_config,
    postgres_engine,
    postgres_settings,
    monkeypatch,
):
    command.upgrade(alembic_config, "head")
    try:
        command.check(alembic_config)
        settings = postgres_settings.model_copy(
            update={"jwt_secret_key": SecretStr(token_urlsafe(32))}
        )
        factory = create_session_factory(postgres_engine)
        actor, outsider, inactive = uuid4(), uuid4(), uuid4()
        with factory.begin() as session:
            for identifier in (actor, outsider, inactive):
                session.add(
                    Admin(
                        id=identifier,
                        email=f"{identifier}@example.test",
                        full_name="Fictional Admin",
                        password_hash="fixture",
                        is_active=identifier != inactive,
                    )
                )
        before = business_counts(postgres_engine)
        monkeypatch.setattr(registry, "evidence", fake_expiry_evidence)

        def headers(identifier):
            return {
                "Authorization": f"Bearer {create_access_token(identifier, settings)}",
            }

        path = "/api/v1/agents"
        source = {"source_type": "SYNTHETIC"}
        auth = headers(actor)
        pending = []
        with TestClient(create_app(settings)) as client:
            assert client.get(path, params=source).status_code == 401
            response = client.get(path, params=source, headers=headers(inactive))
            assert response.status_code == 403
            for action in ("approve", "reject", "request-revision", "race", "expire"):
                key = {**auth, "Idempotency-Key": action}
                body = {**source, "question": "Review expiry"}
                response = client.post(f"{path}/runs", json=body, headers=key)
                assert response.status_code == 200, response.text
                run = response.json()
                assert run["status"] == "WAITING_FOR_APPROVAL"
                duplicate = client.post(f"{path}/runs", json=body, headers=key)
                assert duplicate.json()["id"] == run["id"]
                pending.append((action, run["id"]))
            approvals = client.get(f"{path}/approvals", params=source, headers=auth)
            assert approvals.status_code == 200, approvals.text
            by_run = {entry["run_id"]: entry for entry in approvals.json()["items"]}

        with postgres_engine.connect() as connection:
            assert (
                connection.scalar(
                    text("SELECT count(*) FROM agentic_checkpoint.checkpoints")
                )
                > 0
            )
        expired_id = next(run_id for action, run_id in pending if action == "expire")
        with postgres_engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE agentic.agent_approval_requests "
                    "SET expires_at = now() - interval '1 hour' "
                    "WHERE run_id = :run_id"
                ),
                {"run_id": expired_id},
            )
        # A new application and set of DB connections can resume persisted threads.
        with TestClient(create_app(settings)) as client:
            for action, run_id in pending:
                url = f"{path}/runs/{run_id}"
                assert (
                    client.get(
                        url, params=source, headers=headers(outsider)
                    ).status_code
                    == 404
                )
                assert (
                    client.get(
                        url,
                        params={"source_type": "OPERATIONAL"},
                        headers=auth,
                    ).status_code
                    == 404
                )
                approval = by_run[run_id]
                if action == "expire":
                    expired = client.post(f"{url}/resume", params=source, headers=auth)
                    assert expired.status_code == 200, expired.text
                    assert expired.json()["result"]["decision"] == "expired"
                    continue
                if action == "race":
                    base = f"{path}/approvals/{approval['id']}"
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        outcomes = list(
                            pool.map(
                                lambda verb: client.post(
                                    f"{base}/{verb}",
                                    params=source,
                                    headers=auth,
                                    json={
                                        "version": approval["version"],
                                        "checksum": approval["checksum"],
                                    },
                                ),
                                ("approve", "reject"),
                            )
                        )
                    assert sorted(response.status_code for response in outcomes) == [
                        200,
                        409,
                    ]
                    continue
                decision_url = f"{path}/approvals/{approval['id']}/{action}"
                decision = {
                    "version": approval["version"],
                    "checksum": approval["checksum"],
                }
                bad = client.post(
                    decision_url,
                    params=source,
                    headers=auth,
                    json={**decision, "checksum": "0" * 64},
                )
                assert bad.status_code == 409
                response = client.post(
                    decision_url,
                    params=source,
                    headers=auth,
                    json=decision,
                )
                assert response.status_code == 200, response.text
                assert (
                    client.post(
                        decision_url,
                        params=source,
                        headers=auth,
                        json=decision,
                    ).status_code
                    == 200
                )
                response = client.post(f"{url}/resume", params=source, headers=auth)
                assert response.status_code == 200, response.text
                assert response.json()["status"] in {"PARTIAL", "COMPLETED"}
            monitoring = client.get(
                f"{path}/monitoring/summary", params=source, headers=auth
            )
            assert monitoring.status_code == 200
            assert monitoring.json()["tool_calls"] > 0
        assert business_counts(postgres_engine) == before
        with postgres_engine.connect() as connection:
            with pytest.raises(DBAPIError, match="append-only"):
                connection.execute(text("DELETE FROM agentic.agent_approval_events"))
    finally:
        command.downgrade(alembic_config, "base")
