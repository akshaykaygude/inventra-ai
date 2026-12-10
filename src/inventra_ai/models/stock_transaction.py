"""Immutable stock posting headers."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class StockType(StrEnum):
    STOCK_IN = "STOCK_IN"
    STOCK_OUT = "STOCK_OUT"
    TRANSFER = "TRANSFER"
    ADJUSTMENT_IN = "ADJUSTMENT_IN"
    ADJUSTMENT_OUT = "ADJUSTMENT_OUT"


class StockTransaction(Base):
    __tablename__ = "stock_transactions"
    __table_args__ = (
        UniqueConstraint("transaction_number", name="uq_stock_transaction_number"),
        UniqueConstraint(
            "performed_by_admin_id",
            "operation",
            "idempotency_key",
            name="uq_stock_transaction_request",
        ),
        CheckConstraint(
            "request_fingerprint ~ '^[a-f0-9]{64}$'", name="ck_stock_fingerprint"
        ),
        CheckConstraint("reason ~ '[^[:space:]]'", name="ck_stock_transaction_reason"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    transaction_number: Mapped[str] = mapped_column(String(100))
    transaction_type: Mapped[StockType] = mapped_column(
        Enum(
            StockType,
            native_enum=False,
            create_constraint=True,
            length=30,
            name="ck_stock_type",
        )
    )
    idempotency_key: Mapped[str] = mapped_column(String(128))
    operation: Mapped[str] = mapped_column(
        String(30),
        Computed(
            "CASE WHEN transaction_type IN ('ADJUSTMENT_IN', 'ADJUSTMENT_OUT') "
            "THEN 'ADJUSTMENT' ELSE transaction_type END",
            persisted=True,
        ),
    )
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    reference_type: Mapped[str | None] = mapped_column(String(50))
    reference_number: Mapped[str | None] = mapped_column(String(100))
    reason: Mapped[str] = mapped_column(Text)
    performed_by_admin_id: Mapped[UUID] = mapped_column(
        ForeignKey("admins.id", name="fk_stock_transaction_admin", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
