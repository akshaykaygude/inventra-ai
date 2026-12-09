"""Tests for the application factory and health endpoint."""

from http import HTTPStatus

from fastapi import FastAPI
from fastapi.testclient import TestClient

from inventra_ai.main import app, create_app


def test_create_app() -> None:
    application = create_app()

    assert isinstance(application, FastAPI)
    assert application.title == "Inventra AI"
    assert application.version == "0.1.0"


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "healthy"}
