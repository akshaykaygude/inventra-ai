"""Unit tests for database configuration and lifecycle."""

from http import HTTPStatus
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import QueuePool

from inventra_ai.core.config import Settings, get_settings
from inventra_ai.db.session import (
    DatabaseUnavailable,
    create_db_engine,
    create_session_factory,
    get_db,
)

DATABASE_URL = "postgresql+psycopg://example@127.0.0.1/inventra_ai"


@pytest.mark.parametrize(
    "url",
    [
        "sqlite:///inventra_ai",
        "postgresql://example:hidden-value@localhost/inventra_ai",
        "postgresql+psycopg://example:hidden-value@localhost",
        "postgresql+psycopg://example:hidden-value@localhost:bad/inventra_ai",
        DATABASE_URL + "?dbname=other",
        DATABASE_URL + "?sslmode=disable&sslmode=require",
    ],
)
def test_rejects_invalid_database_url(
    isolated_settings: Path, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    monkeypatch.setenv("INVENTRA_DATABASE_URL", url)
    with pytest.raises(ValidationError, match="database_url") as error:
        get_settings()
    assert "hidden-value" not in str(error.value)


@pytest.mark.parametrize(
    "name", ["POOL_SIZE", "MAX_OVERFLOW", "POOL_TIMEOUT", "CONNECT_TIMEOUT"]
)
def test_rejects_negative_pool_configuration(
    isolated_settings: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setenv(f"INVENTRA_DATABASE_{name}", "-1")
    with pytest.raises(ValidationError, match=f"database_{name.lower()}"):
        get_settings()


def test_database_settings_and_engine(
    isolated_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INVENTRA_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("INVENTRA_DATABASE_POOL_SIZE", "2")
    monkeypatch.setenv("INVENTRA_DATABASE_MAX_OVERFLOW", "0")
    monkeypatch.setenv("INVENTRA_DATABASE_POOL_TIMEOUT", "4")
    monkeypatch.setenv("INVENTRA_DATABASE_CONNECT_TIMEOUT", "6")
    engine = create_db_engine(get_settings())
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert isinstance(engine.pool, QueuePool)
        assert engine.pool.size() == 2
        assert engine.pool.timeout() == 4
        assert engine.pool.checkedout() == 0

        @event.listens_for(engine, "do_connect")
        def inspect_connection(dialect, connection_record, args, params):
            assert params["connect_timeout"] == 6
            raise RuntimeError("Prevent connection during unit test")

        with create_session_factory(engine)() as session:
            assert session.get_bind() is engine
            with pytest.raises(RuntimeError, match="Prevent connection"):
                session.connection()
    finally:
        engine.dispose()


def test_get_db_closes_and_rolls_back() -> None:
    request = MagicMock(spec=Request)
    session = request.app.state.db_session_factory.return_value
    managed_session = session.__enter__.return_value
    dependency = get_db(request)
    assert next(dependency) is managed_session
    with pytest.raises(RuntimeError, match="request failed"):
        dependency.throw(RuntimeError("request failed"))
    managed_session.rollback.assert_called_once_with()
    session.__exit__.assert_called_once()

    session.reset_mock()
    managed_session.reset_mock()
    dependency = get_db(request)
    assert next(dependency) is managed_session
    with pytest.raises(StopIteration):
        next(dependency)
    managed_session.rollback.assert_not_called()
    session.__exit__.assert_called_once_with(None, None, None)


def test_missing_database_configuration(isolated_settings: Path) -> None:
    from inventra_ai.main import create_app

    with pytest.raises(DatabaseUnavailable, match="INVENTRA_DATABASE_URL"):
        create_db_engine(Settings())

    with TestClient(create_app(Settings())) as client:
        assert client.get("/api/v1/health").json() == {"status": "healthy"}
        response = client.get("/api/v1/health/ready")
    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json() == {"status": "not_ready", "database": "unavailable"}


def test_readiness_masks_database_errors_and_disposes_engine(
    isolated_settings: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from inventra_ai import main

    engine = Mock()
    monkeypatch.setattr(main, "create_db_engine", Mock(return_value=engine))
    factory = MagicMock()
    monkeypatch.setattr(main, "create_session_factory", Mock(return_value=factory))
    session = factory.return_value.__enter__.return_value
    session.execute.side_effect = OperationalError(
        None, None, Exception("hidden-value")
    )

    with TestClient(main.create_app(Settings(database_url=DATABASE_URL))) as client:
        response = client.get("/api/v1/health/ready")
        assert client.get("/api/v1/health").status_code == HTTPStatus.OK
    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json() == {"status": "not_ready", "database": "unavailable"}
    session.rollback.assert_called_once_with()
    engine.dispose.assert_called_once_with()
