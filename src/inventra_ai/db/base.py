"""Shared SQLAlchemy metadata for models and Alembic."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for future database models."""
