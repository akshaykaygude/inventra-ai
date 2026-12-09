"""Shared fixtures for application tests."""

import os
from collections.abc import Iterator
from pathlib import Path
from secrets import token_urlsafe

import pytest
from alembic.config import Config
from pydantic import SecretStr, ValidationError
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine, make_url

from inventra_ai.core.config import Settings, get_settings
from inventra_ai.db.session import create_db_engine

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture
def isolated_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Path]:
    """Use a fresh settings cache and a directory without a local .env file."""
    monkeypatch.chdir(tmp_path)
    for name in tuple(os.environ):
        if name.upper().startswith("INVENTRA_"):
            monkeypatch.delenv(name)

    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


@pytest.fixture
def jwt_settings(isolated_settings: Path) -> Settings:
    """Supply a fresh signing secret without using developer settings."""
    return Settings(jwt_secret_key=token_urlsafe(32))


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


@pytest.fixture
def alembic_config(postgres_settings: Settings, postgres_engine: Engine) -> Config:
    """Allow migrations only on the empty, dedicated test database."""
    from alembic.migration import MigrationContext

    with postgres_engine.connect() as connection:
        assert (
            connection.scalar(text("SELECT current_database()")) == "inventra_ai_test"
        )
        tables = set(inspect(connection).get_table_names())
        assert tables <= {"alembic_version"}, "Use a disposable test database"
        assert MigrationContext.configure(connection).get_current_heads() == ()
    return Config(str(ALEMBIC_INI), attributes={"settings": postgres_settings})
