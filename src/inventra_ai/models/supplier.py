"""Persistence model for supplier records."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("code", name="uq_suppliers_code"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_suppliers_code"),
        CheckConstraint(
            "name ~ '[^[:space:]]' AND city ~ '[^[:space:]]' "
            "AND address_line_1 ~ '[^[:space:]]'",
            name="ck_suppliers_required",
        ),
        CheckConstraint("country ~ '^[A-Z]{2}$'", name="ck_suppliers_country"),
        CheckConstraint("payment_terms_days >= 0", name="ck_suppliers_payment_terms"),
        CheckConstraint(
            "gstin IS NULL OR (country = 'IN' AND gstin ~ "
            "'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$')",
            name="ck_suppliers_gstin",
        ),
        Index("ix_suppliers_country_active", "country", "is_active"),
        Index("ix_suppliers_gstin", "gstin"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(150))
    business_name: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(30))
    website: Mapped[str | None] = mapped_column(String(500))
    gstin: Mapped[str | None] = mapped_column(String(15))
    tax_id: Mapped[str | None] = mapped_column(String(100))
    address_line_1: Mapped[str] = mapped_column(String(255))
    address_line_2: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(2), default="IN", server_default="IN")
    postal_code: Mapped[str | None] = mapped_column(String(20))
    payment_terms_days: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
