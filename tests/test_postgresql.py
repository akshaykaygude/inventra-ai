"""Integration tests for a disposable PostgreSQL database."""

import os
from collections.abc import Iterator
from http import HTTPStatus
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.core.config import Settings
from inventra_ai.db.session import create_db_engine

pytestmark = pytest.mark.postgresql
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture(scope="session")
def postgres_url() -> SecretStr:
    """Capture only the explicit test URL before isolating the environment."""
    url = os.environ.get("INVENTRA_TEST_DATABASE_URL")
    if not url and os.environ.get("INVENTRA_REQUIRE_POSTGRESQL") != "1":
        pytest.skip("Set INVENTRA_TEST_DATABASE_URL to run PostgreSQL tests")
    if not url:
        pytest.fail("INVENTRA_TEST_DATABASE_URL is required", pytrace=False)
    return SecretStr(url)


@pytest.fixture
def postgres_settings(postgres_url: SecretStr, isolated_settings: Path) -> Settings:
    try:
        settings = Settings(database_url=postgres_url, environment="testing")
    except ValidationError:
        pytest.fail("Invalid PostgreSQL integration test configuration", pytrace=False)
    if make_url(postgres_url.get_secret_value()).database != "inventra_ai_test":
        pytest.fail("Integration tests require the inventra_ai_test database")
    return settings


@pytest.fixture
def postgres_engine(postgres_settings: Settings) -> Iterator[Engine]:
    engine = create_db_engine(postgres_settings)
    try:
        yield engine
    finally:
        engine.dispose()


def test_postgresql_connection(postgres_engine: Engine) -> None:
    try:
        with postgres_engine.connect() as connection:
            assert connection.scalar(text("SELECT 1")) == 1
            assert connection.scalar(text("SELECT current_database()")) == (
                "inventra_ai_test"
            )
            assert connection.scalar(text("SHOW server_version"))
    except SQLAlchemyError:
        pytest.fail("Could not query the dedicated PostgreSQL database", pytrace=False)


def test_postgresql_readiness(postgres_settings: Settings) -> None:
    from inventra_ai.main import create_app

    with TestClient(create_app(postgres_settings)) as client:
        assert client.get("/api/v1/health").json() == {"status": "healthy"}
        response = client.get("/api/v1/health/ready")
    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ready", "database": "connected"}


def test_alembic_baseline_round_trip(
    postgres_settings: Settings, postgres_engine: Engine
) -> None:
    config = Config(str(ALEMBIC_INI), attributes={"settings": postgres_settings})
    with postgres_engine.connect() as connection:
        assert connection.scalar(text("SELECT current_database()")) == (
            "inventra_ai_test"
        )
        tables = set(inspect(connection).get_table_names())
        assert tables <= {"alembic_version"}, "Use a disposable test database"
        assert MigrationContext.configure(connection).get_current_heads() == ()

    command.upgrade(config, "head")
    try:
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261209_0001",
            )
            assert inspect(connection).get_table_names() == ["alembic_version"]

        command.downgrade(config, "base")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == ()

        command.upgrade(config, "head")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261209_0001",
            )
    finally:
        command.downgrade(config, "base")
