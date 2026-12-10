"""Immutable goods receipt header."""

from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from inventra_ai.db.base import Base

if TYPE_CHECKING:
    from inventra_ai.models.goods_receipt_item import GoodsReceiptItem


class GoodsReceipt(Base):
    items: Mapped[list["GoodsReceiptItem"]] = relationship(
        viewonly=True, order_by="GoodsReceiptItem.created_at, GoodsReceiptItem.id"
    )
    __tablename__ = "goods_receipts"
    __table_args__ = (
        UniqueConstraint("receipt_number", name="uq_receipt_number"),
        UniqueConstraint(
            "received_by_admin_id", "idempotency_key", name="uq_receipt_request"
        ),
        UniqueConstraint("id", "purchase_order_id", name="uq_receipt_order_identity"),
        CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'", name="ck_receipt_fingerprint"
        ),
        Index("ix_receipt_order_date", "purchase_order_id", "posted_on"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    purchase_order_id: Mapped[UUID] = mapped_column(
        ForeignKey("purchase_orders.id", name="fk_receipt_order", ondelete="RESTRICT")
    )
    received_by_admin_id: Mapped[UUID] = mapped_column(
        ForeignKey("admins.id", name="fk_receipt_admin", ondelete="RESTRICT")
    )
    receipt_number: Mapped[str] = mapped_column(String(100))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    supplier_delivery_reference: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    posted_on: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
