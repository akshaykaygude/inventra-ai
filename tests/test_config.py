"""Tests for environment configuration and application integration."""

from http import HTTPStatus
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from inventra_ai.core.config import Settings, get_settings


def test_default_settings(isolated_settings: Path) -> None:
    settings = get_settings()

    assert settings.model_dump() == {
        "app_name": "Inventra AI",
        "app_version": "0.1.0",
        "environment": "development",
        "business_timezone": "Asia/Kolkata",
        "debug": False,
        "api_v1_prefix": "/api/v1",
        "database_url": None,
        "database_pool_size": 5,
        "database_max_overflow": 5,
        "database_pool_timeout": 5,
        "database_connect_timeout": 3,
        "jwt_secret_key": None,
        "jwt_access_token_expire_minutes": 30,
        "jwt_issuer": "inventra-ai",
        "jwt_audience": "inventra-ai-admin",
    }
    assert get_settings() is settings


def test_environment_overrides_dotenv(
    isolated_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (isolated_settings / ".env").write_text(
        "INVENTRA_APP_NAME=From dotenv\nINVENTRA_APP_VERSION=2.0.0\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("INVENTRA_APP_NAME", "From environment")
    monkeypatch.setenv("INVENTRA_ENVIRONMENT", "testing")
    monkeypatch.setenv("INVENTRA_BUSINESS_TIMEZONE", "America/New_York")
    monkeypatch.setenv("INVENTRA_DEBUG", "true")
    monkeypatch.setenv("INVENTRA_API_V1_PREFIX", "/custom/v1")

    settings = get_settings()

    assert settings.app_name == "From environment"
    assert settings.app_version == "2.0.0"
    assert settings.environment == "testing"
    assert settings.business_timezone == "America/New_York"
    assert settings.debug is True
    assert settings.api_v1_prefix == "/custom/v1"


def test_invalid_environment(
    isolated_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INVENTRA_ENVIRONMENT", "staging")

    with pytest.raises(ValidationError, match="environment"):
        get_settings()


@pytest.mark.parametrize("prefix", ["api/v1", "/api/v1/"])
def test_invalid_api_prefix(isolated_settings: Path, prefix: str) -> None:
    with pytest.raises(ValidationError, match="api_v1_prefix"):
        Settings(api_v1_prefix=prefix)


def test_factory_uses_injected_settings(isolated_settings: Path) -> None:
    from inventra_ai.main import create_app

    settings = Settings(
        app_name="Inventra Test",
        app_version="2.0.0",
        environment="testing",
        debug=True,
        api_v1_prefix="/custom/v1",
    )
    app = create_app(settings)

    assert app.title == settings.app_name
    assert app.version == settings.app_version
    assert app.debug is True
    with TestClient(app) as client:
        response = client.get("/custom/v1/health")
        default_response = client.get("/api/v1/health")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "healthy"}
    assert default_response.status_code == HTTPStatus.NOT_FOUND
