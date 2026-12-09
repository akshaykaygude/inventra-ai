"""SQLAlchemy model for administrators."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, String, Text, UniqueConstraint, func
from sqlalchemy import true as sql_true
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class Admin(Base):
    """An administrator account with a normalized email and password hash."""

    __tablename__ = "admins"
    __table_args__ = (
        UniqueConstraint("email", name="uq_admins_email"),
        CheckConstraint(
            """email = lower(email COLLATE "C") AND email !~ '[[:space:]]'
            AND email <> ''""",
            name="ck_admins_normalized_email",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(254))
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(
        Text, deferred=True, deferred_raiseload=True
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sql_true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
