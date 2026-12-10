"""Persistence model for supplier contact records."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from inventra_ai.db.base import Base
from inventra_ai.models.supplier import Supplier


class SupplierContact(Base):
    __tablename__ = "supplier_contacts"
    __table_args__ = (
        CheckConstraint("full_name ~ '[^[:space:]]'", name="ck_supplier_contacts_name"),
        CheckConstraint(
            "COALESCE(email ~ '[^[:space:]]', false) OR "
            "COALESCE(phone ~ '[^[:space:]]', false)",
            name="ck_supplier_contacts_method",
        ),
        CheckConstraint(
            "NOT is_primary OR is_active", name="ck_supplier_contacts_primary"
        ),
        Index("ix_supplier_contacts_supplier_active", "supplier_id", "is_active"),
        Index(
            "uq_supplier_contacts_active_primary",
            "supplier_id",
            unique=True,
            postgresql_where=text("is_active AND is_primary"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    supplier_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "suppliers.id", name="fk_supplier_contacts_supplier", ondelete="RESTRICT"
        )
    )
    full_name: Mapped[str] = mapped_column(String(150))
    designation: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(30))
    is_primary: Mapped[bool] = mapped_column(default=False, server_default=false())
    supplier: Mapped["Supplier"] = relationship()
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
