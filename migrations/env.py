"""Run migrations against the configured PostgreSQL database."""

from alembic import context
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai import models  # noqa: F401 - register model metadata for Alembic
from inventra_ai.agentic_ai.state import tables as agentic_tables  # noqa: F401
from inventra_ai.automation import tables as automation_tables  # noqa: F401
from inventra_ai.core.config import Settings
from inventra_ai.data_engineering.contracts import analytics  # noqa: F401
from inventra_ai.db.base import Base
from inventra_ai.db.session import DatabaseUnavailable, create_db_engine
from inventra_ai.genai.vectorstore import tables as genai_tables  # noqa: F401
from inventra_ai.ml.registry import tables as ml_tables  # noqa: F401


def include_name(name, type_, parent_names):
    if type_ == "schema":
        return name in (None, "analytics", "ml", "genai", "agentic", "automation")
    return True


def run_migrations() -> None:
    """Use application settings or explicitly injected migration settings."""
    if context.is_offline_mode():
        context.configure(dialect_name="postgresql", target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
        return

    settings = context.config.attributes.get("settings")
    if settings is None:
        settings = Settings()
    engine = create_db_engine(settings)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                include_schemas=True,
                include_name=include_name,
            )
            with context.begin_transaction():
                context.run_migrations()
    except SQLAlchemyError:
        raise DatabaseUnavailable("Database migration failed") from None
    finally:
        engine.dispose()


run_migrations()
