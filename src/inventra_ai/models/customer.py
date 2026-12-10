"""Customer master data."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    String,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("code", name="uq_customer_code"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_customer_code"),
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_customer_name"),
        CheckConstraint(
            "customer_type IN ('INDIVIDUAL', 'BUSINESS')", name="ck_customer_type"
        ),
        CheckConstraint("country ~ '^[A-Z]{2}$'", name="ck_customer_country"),
        CheckConstraint(
            "gstin IS NULL OR (country = 'IN' AND gstin ~ "
            "'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$')",
            name="ck_customer_gstin",
        ),
        Index("ix_customer_active_country", "is_active", "country"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(150))
    customer_type: Mapped[str] = mapped_column(String(10))
    business_name: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(30))
    gstin: Mapped[str | None] = mapped_column(String(15))
    address_line_1: Mapped[str | None] = mapped_column(String(255))
    address_line_2: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(2), default="IN", server_default="IN")
    postal_code: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        onupdate=func.clock_timestamp(),
    )
