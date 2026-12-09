"""Real PostgreSQL coverage for Admin provisioning and authorization."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from http import HTTPStatus
from secrets import token_urlsafe
from threading import Barrier

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from inventra_ai.core.config import Settings
from inventra_ai.core.security import hash_password, password_needs_rehash
from inventra_ai.db.session import create_session_factory
from inventra_ai.models import Admin
from inventra_ai.services.auth import (
    AdminAlreadyInitialized,
    find_admin_by_email,
    initialize_admin,
)

pytestmark = pytest.mark.postgresql
EMAIL = "admin@example.com"


@pytest.fixture
def admin_schema(alembic_config: Config) -> Iterator[None]:
    command.upgrade(alembic_config, "head")
    try:
        yield
    finally:
        command.downgrade(alembic_config, "base")


def test_admin_login_and_profile(
    admin_schema: None, postgres_settings: Settings, postgres_engine: Engine
) -> None:
    from inventra_ai.main import create_app

    settings = Settings(
        database_url=postgres_settings.database_url, jwt_secret_key=token_urlsafe(32)
    )
    session_factory = create_session_factory(postgres_engine)
    password = token_urlsafe(18)
    old_hash = PasswordHasher(time_cost=2).hash(password)
    with session_factory.begin() as session:
        session.add(Admin(email=EMAIL, full_name="Test Admin", password_hash=old_hash))

    login_path = "/api/v1/auth/login"
    me_path = "/api/v1/auth/me"
    with TestClient(create_app(settings)) as client:
        wrong = client.post(login_path, data={"username": EMAIL, "password": "wrong"})
        absent = client.post(
            login_path, data={"username": "absent@example.com", "password": "wrong"}
        )
        assert wrong.status_code == absent.status_code == HTTPStatus.UNAUTHORIZED
        assert wrong.json() == absent.json() == {"detail": "Invalid credentials"}

        result = client.post(
            login_path,
            data={"username": " Admin@EXAMPLE.COM ", "password": password},
        )
        assert result.status_code == HTTPStatus.OK
        assert result.headers["Cache-Control"] == "no-store"
        payload = result.json()
        assert payload.keys() == {"access_token", "token_type"}
        assert payload["token_type"] == "bearer"
        headers = {"Authorization": f"Bearer {payload['access_token']}"}
        assert client.get(me_path).status_code == HTTPStatus.UNAUTHORIZED
        invalid = client.get(me_path, headers={"Authorization": "Bearer invalid"})
        assert invalid.status_code == HTTPStatus.UNAUTHORIZED

        profile = client.get(me_path, headers=headers)
        assert profile.status_code == HTTPStatus.OK
        with session_factory() as session:
            admin = find_admin_by_email(session, EMAIL)
            assert admin is not None
            assert not password_needs_rehash(admin.password_hash)
            assert admin.created_at.utcoffset() == timedelta(0)
            assert admin.updated_at.utcoffset() == timedelta(0)
            assert profile.json() == {
                "id": str(admin.id),
                "email": EMAIL,
                "full_name": "Test Admin",
                "is_active": True,
            }

        with session_factory.begin() as session:
            session.execute(
                update(Admin).where(Admin.email == EMAIL).values(is_active=False)
            )
        assert client.get(me_path, headers=headers).status_code == HTTPStatus.FORBIDDEN
        inactive = client.post(
            login_path, data={"username": EMAIL, "password": password}
        )
        assert inactive.status_code == HTTPStatus.UNAUTHORIZED
        assert inactive.json() == {"detail": "Invalid credentials"}

        with session_factory.begin() as session:
            session.delete(session.scalar(select(Admin).where(Admin.email == EMAIL)))
        assert (
            client.get(me_path, headers=headers).status_code == HTTPStatus.UNAUTHORIZED
        )


def test_database_enforces_normalized_email(
    admin_schema: None, postgres_engine: Engine
) -> None:
    factory = create_session_factory(postgres_engine)
    password = token_urlsafe(18)
    with factory() as session:
        initialize_admin(session, " Admin@EXAMPLE.COM ", "First Admin", password)

    password_hash = hash_password(password)
    for invalid_email in (EMAIL, "ADMIN@example.com", "admin@example.com\t"):
        with pytest.raises(IntegrityError), factory.begin() as session:
            session.add(
                Admin(
                    email=invalid_email,
                    full_name="Duplicate",
                    password_hash=password_hash,
                )
            )
    with factory() as session:
        stored = session.scalar(select(Admin))
        assert stored.email == EMAIL
        assert stored.is_active


def test_initialization_serializes_concurrent_attempts(
    admin_schema: None, postgres_engine: Engine
) -> None:
    factory = create_session_factory(postgres_engine)
    start = Barrier(2)

    def attempt(email: str) -> bool:
        start.wait(timeout=10)
        with factory() as session:
            try:
                initialize_admin(session, email, "First Admin", token_urlsafe(18))
            except AdminAlreadyInitialized:
                return False
        return True

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(attempt, (EMAIL, "other@example.com")))
    assert sorted(results) == [False, True]
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Admin)) == 1


def test_interactive_initialization(
    admin_schema: None,
    postgres_settings: Settings,
    postgres_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from inventra_ai.cli import create_admin

    monkeypatch.setenv(
        "INVENTRA_DATABASE_URL", postgres_settings.database_url.get_secret_value()
    )
    password = token_urlsafe(18)
    inputs = iter((EMAIL, "CLI Admin", "another@example.com", "Another Admin"))
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    monkeypatch.setattr(create_admin, "getpass", lambda _: password)
    assert create_admin.main() == 0
    assert create_admin.main() == 1
    captured = capsys.readouterr()
    assert password not in captured.out + captured.err
    assert "An Admin already exists." in captured.err
    with create_session_factory(postgres_engine)() as session:
        assert session.scalar(select(func.count()).select_from(Admin)) == 1
