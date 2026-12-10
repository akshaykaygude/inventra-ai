"""Append-only purchase order history."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base
from inventra_ai.models.purchase_order import PurchaseStatus


class PurchaseOrderEvent(Base):
    __tablename__ = "purchase_order_events"
    __table_args__ = (
        Index("ix_purchase_event_order", "order_id", "created_at"),
        CheckConstraint("reason ~ '[^[:space:]]'", name="ck_purchase_event_reason"),
        CheckConstraint(
            "(previous_status IS NULL AND new_status = 'DRAFT') OR "
            "(previous_status IS NOT NULL AND ("
            "(previous_status = 'DRAFT' "
            "AND new_status IN ('CONFIRMED', 'CANCELLED')) OR "
            "(previous_status = 'CONFIRMED' AND new_status IN "
            "('PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED')) OR "
            "(previous_status = 'PARTIALLY_RECEIVED' AND new_status IN "
            "('PARTIALLY_RECEIVED', 'RECEIVED', 'CLOSED'))"
            "))",
            name="ck_purchase_event_transition",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "purchase_orders.id", name="fk_purchase_event_order", ondelete="RESTRICT"
        )
    )
    changed_by_admin_id: Mapped[UUID] = mapped_column(
        ForeignKey("admins.id", name="fk_purchase_event_admin", ondelete="RESTRICT")
    )
    previous_status: Mapped[PurchaseStatus | None] = mapped_column(
        Enum(
            PurchaseStatus,
            native_enum=False,
            create_constraint=True,
            length=30,
            name="ck_purchase_event_previous",
        ),
    )
    new_status: Mapped[PurchaseStatus] = mapped_column(
        Enum(
            PurchaseStatus,
            native_enum=False,
            create_constraint=True,
            length=30,
            name="ck_purchase_event_status",
        ),
    )
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
