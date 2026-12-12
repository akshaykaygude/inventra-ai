"""Provision an Admin on an explicitly named disposable E2E database."""

import os

from sqlalchemy import inspect
from sqlalchemy.engine import make_url

from inventra_ai.core.config import Settings
from inventra_ai.core.security import hash_password
from inventra_ai.db.session import create_db_engine, create_session_factory
from inventra_ai.models import Admin


def main() -> None:
    settings = Settings()
    url = settings.database_url
    if url is None or make_url(url.get_secret_value()).database not in {
        "inventra_ai_test",
        "inventra_ai_frontend_test",
    }:
        raise RuntimeError("Use an explicitly named disposable test database")
    engine = create_db_engine(settings)
    try:
        if not inspect(engine).has_table("admins"):
            raise RuntimeError("Apply Alembic migrations before seeding")
        factory = create_session_factory(engine)
        with factory.begin() as session:
            session.add(
                Admin(
                    email=os.environ["INVENTRA_E2E_ADMIN_EMAIL"],
                    full_name="Fictional Admin",
                    password_hash=hash_password(
                        os.environ["INVENTRA_E2E_ADMIN_PASSWORD"]
                    ),
                )
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
