"""Immutable sales dispatch header."""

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
    from inventra_ai.models.sales_dispatch_item import SalesDispatchItem


class SalesDispatch(Base):
    items: Mapped[list["SalesDispatchItem"]] = relationship(
        viewonly=True, order_by="SalesDispatchItem.created_at, SalesDispatchItem.id"
    )
    __tablename__ = "sales_dispatches"
    __table_args__ = (
        UniqueConstraint("dispatch_number", name="uq_dispatch_number"),
        UniqueConstraint(
            "dispatched_by_admin_id", "idempotency_key", name="uq_dispatch_request"
        ),
        UniqueConstraint("id", "sales_order_id", name="uq_dispatch_order_identity"),
        CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'", name="ck_dispatch_fingerprint"
        ),
        Index("ix_dispatch_order_date", "sales_order_id", "posted_on"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    sales_order_id: Mapped[UUID] = mapped_column(
        ForeignKey("sales_orders.id", name="fk_dispatch_order", ondelete="RESTRICT")
    )
    dispatched_by_admin_id: Mapped[UUID] = mapped_column(
        ForeignKey("admins.id", name="fk_dispatch_admin", ondelete="RESTRICT")
    )
    dispatch_number: Mapped[str] = mapped_column(String(100))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    notes: Mapped[str | None] = mapped_column(Text)
    posted_on: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
