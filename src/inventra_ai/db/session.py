"""Synchronous PostgreSQL engine and request-scoped sessions."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from inventra_ai.core.config import Settings


class DatabaseUnavailable(RuntimeError):
    """A database operation failed without disclosing connection details."""


def create_db_engine(settings: Settings) -> Engine:
    """Create a pooled engine without opening a database connection."""
    if settings.database_url is None:
        raise DatabaseUnavailable("INVENTRA_DATABASE_URL is not configured")
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout,
        connect_args={
            "connect_timeout": settings.database_connect_timeout,
            "options": "-c timezone=UTC",
        },
        hide_parameters=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Bind a session factory to the database engine."""
    return sessionmaker(bind=engine)


@contextmanager
def db_session(request: Request) -> Iterator[Session]:
    """Open a session and roll back if the operation fails."""
    factory = request.app.state.db_session_factory
    if factory is None:
        raise DatabaseUnavailable("INVENTRA_DATABASE_URL is not configured")
    try:
        with factory() as session:
            try:
                yield session
            except Exception:
                session.rollback()
                raise
    except SQLAlchemyError:
        raise DatabaseUnavailable("Database operation failed") from None


def get_db(request: Request) -> Iterator[Session]:
    """Provide a managed database session as a FastAPI dependency."""
    with db_session(request) as session:
        yield session
