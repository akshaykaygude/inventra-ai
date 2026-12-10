"""Purchase order headers and state."""

from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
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
    from inventra_ai.models.purchase_order_item import PurchaseOrderItem


class PurchaseStatus(StrEnum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
    RECEIVED = "RECEIVED"
    CANCELLED = "CANCELLED"
    CLOSED = "CLOSED"


class PurchaseOrder(Base):
    items: Mapped[list["PurchaseOrderItem"]] = relationship(
        viewonly=True, order_by="PurchaseOrderItem.created_at, PurchaseOrderItem.id"
    )
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("order_number", name="uq_purchase_order_number"),
        UniqueConstraint("id", "supplier_id", name="uq_purchase_order_supplier"),
        CheckConstraint(
            "currency IN ('INR', 'USD', 'EUR', 'GBP')",
            name="ck_purchase_order_currency",
        ),
        CheckConstraint(
            "expected_delivery_date >= order_date", name="ck_purchase_order_dates"
        ),
        Index("ix_purchase_order_party_status", "supplier_id", "status"),
        Index("ix_purchase_order_warehouse_status", "warehouse_id", "status"),
        Index("ix_purchase_order_date", "order_date"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_number: Mapped[str] = mapped_column(String(100))
    supplier_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "suppliers.id", name="fk_purchase_order_supplier", ondelete="RESTRICT"
        )
    )
    warehouse_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "warehouses.id", name="fk_purchase_order_warehouse", ondelete="RESTRICT"
        )
    )
    created_by_admin_id: Mapped[UUID] = mapped_column(
        ForeignKey("admins.id", name="fk_purchase_order_admin", ondelete="RESTRICT")
    )
    order_date: Mapped[date]
    expected_delivery_date: Mapped[date | None]
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[PurchaseStatus] = mapped_column(
        Enum(
            PurchaseStatus,
            native_enum=False,
            create_constraint=True,
            length=30,
            name="ck_purchase_order_status",
        ),
        default=PurchaseStatus.DRAFT,
        server_default=PurchaseStatus.DRAFT,
    )
    notes: Mapped[str | None] = mapped_column(Text)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_on: Mapped[date | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        onupdate=func.clock_timestamp(),
    )
