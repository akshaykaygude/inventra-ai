"""Real pgvector ingestion, current versions and private conversations."""

from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from inventra_ai.core.security import create_access_token
from inventra_ai.genai.vectorstore.tables import chunk_embeddings, response_citations
from inventra_ai.models import Admin
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client

pytestmark = pytest.mark.postgresql
ROOT = "/api/v1/genai"
SOURCE = {"source_type": "SYNTHETIC"}


def test_genai_versioned_hybrid_assistant(
    client, postgres_engine, tmp_path, monkeypatch
):
    config = tmp_path / "demo.toml"
    config.write_text('provider = "demo"\ndemo_enabled = true\n', encoding="utf-8")
    monkeypatch.setenv("INVENTRA_GENAI_CONFIG", str(config))
    response = client.post(
        ROOT + "/knowledge-bases", params=SOURCE, json={"name": "Fixture"}
    )
    assert response.status_code == 201, response.text
    kb_id = response.json()["id"]
    url = ROOT + f"/knowledge-bases/{kb_id}/documents"
    params = SOURCE | {"filename": "qa.md"}
    prior = b"# Policy\nThe QA-FEFO-11 review covers 20 days."
    updated = b"# Policy\nThe QA-FEFO-11 review covers 30 days."
    original = client.post(url, params=params, content=prior).json()
    assert original["status"] == "COMPLETED", original
    assert client.post(url, params=params, content=prior).json()["duplicate"]
    latest = client.post(url, params=params, content=updated).json()
    assert latest["status"] == "COMPLETED"
    doc_id = latest["document_id"]
    search = SOURCE | {"knowledge_base_id": kb_id, "query": "QA-FEFO-11"}
    for mode in ("keyword", "semantic", "hybrid"):
        response = client.post(ROOT + f"/search/{mode}", json=search)
        assert response.status_code == 200, response.text
        assert response.json()["items"][0]["metadata"]["version"] == 2
    unauthorized_source = client.post(
        ROOT + "/search/keyword", json=search | {"source_type": "OPERATIONAL"}
    )
    assert unauthorized_source.status_code == 404
    answer = client.post(
        ROOT + "/assistant/chat",
        json={
            **SOURCE,
            "knowledge_base_id": kb_id,
            "question": "How long is policy QA-FEFO-11?",
        },
    )
    assert answer.status_code == 200, answer.text
    output = answer.json()
    assert output["status"] == "answered", output
    assert "30 days" in output["answer"]
    help_output = client.post(
        ROOT + "/assistant/chat",
        json={
            **SOURCE,
            "question": "What can you do?",
        },
    ).json()
    assert help_output["status"] == "help" and help_output["provider"] is None
    answer_id = output["conversation_id"]
    messages = client.get(ROOT + f"/conversations/{answer_id}/messages", params=SOURCE)
    assert len(messages.json()["items"]) == 2
    with Session(postgres_engine) as session, session.begin():
        other_id = uuid4()
        password_hash = session.scalar(select(Admin.password_hash).limit(1))
        session.add(
            Admin(
                id=other_id,
                email="other-qa@example.com",
                full_name="Other QA Admin",
                password_hash=password_hash,
                is_active=True,
            )
        )
        inactive = session.scalar(select(Admin.id).where(~Admin.is_active))
    for principal, expected in ((other_id, 404), (inactive, 403)):
        token = create_access_token(principal, client.app.state.settings)
        headers = {"Authorization": "Bearer " + token}
        assert (
            client.get(
                ROOT + f"/knowledge-bases/{kb_id}", params=SOURCE, headers=headers
            ).status_code
            == expected
        )
        assert (
            client.get(
                ROOT + f"/conversations/{answer_id}", params=SOURCE, headers=headers
            ).status_code
            == expected
        )
    client.post(ROOT + f"/documents/{doc_id}/archive", params=SOURCE).raise_for_status()
    assert client.post(ROOT + "/search/hybrid", json=search).json()["items"] == []
    with postgres_engine.connect() as connection:
        assert connection.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname='vector'")
        )
        assert (
            connection.scalar(select(func.count()).select_from(chunk_embeddings)) == 2
        )
        assert (
            connection.scalar(select(func.count()).select_from(response_citations)) >= 1
        )
    headers = client.headers.pop("Authorization")
    assert client.get(ROOT + "/knowledge-bases", params=SOURCE).status_code == 401
    client.headers["Authorization"] = headers
