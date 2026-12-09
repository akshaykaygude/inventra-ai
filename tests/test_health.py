"""Tests for the application factory and health endpoint."""

from http import HTTPStatus
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_create_app(isolated_settings: Path) -> None:
    from inventra_ai.main import create_app

    application = create_app()

    assert isinstance(application, FastAPI)
    assert application.title == "Inventra AI"
    assert application.version == "0.1.0"


def test_health_endpoint(isolated_settings: Path) -> None:
    from inventra_ai.main import create_app

    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "healthy"}
