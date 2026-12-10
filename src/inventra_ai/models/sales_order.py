"""Sales order headers and state."""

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
    from inventra_ai.models.sales_order_item import SalesOrderItem


class SalesStatus(StrEnum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"
    PARTIALLY_FULFILLED = "PARTIALLY_FULFILLED"
    FULFILLED = "FULFILLED"
    CANCELLED = "CANCELLED"
    CLOSED = "CLOSED"


class SalesOrder(Base):
    items: Mapped[list["SalesOrderItem"]] = relationship(
        viewonly=True, order_by="SalesOrderItem.created_at, SalesOrderItem.id"
    )
    __tablename__ = "sales_orders"
    __table_args__ = (
        UniqueConstraint("order_number", name="uq_sales_order_number"),
        CheckConstraint(
            "currency IN ('INR', 'USD', 'EUR', 'GBP')", name="ck_sales_order_currency"
        ),
        CheckConstraint(
            "expected_dispatch_date >= order_date", name="ck_sales_order_dates"
        ),
        Index("ix_sales_order_party_status", "customer_id", "status"),
        Index("ix_sales_order_warehouse_status", "warehouse_id", "status"),
        Index("ix_sales_order_date", "order_date"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_number: Mapped[str] = mapped_column(String(100))
    customer_id: Mapped[UUID] = mapped_column(
        ForeignKey("customers.id", name="fk_sales_order_customer", ondelete="RESTRICT")
    )
    warehouse_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "warehouses.id", name="fk_sales_order_warehouse", ondelete="RESTRICT"
        )
    )
    created_by_admin_id: Mapped[UUID] = mapped_column(
        ForeignKey("admins.id", name="fk_sales_order_admin", ondelete="RESTRICT")
    )
    order_date: Mapped[date]
    expected_dispatch_date: Mapped[date | None]
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[SalesStatus] = mapped_column(
        Enum(
            SalesStatus,
            native_enum=False,
            create_constraint=True,
            length=30,
            name="ck_sales_order_status",
        ),
        default=SalesStatus.DRAFT,
        server_default=SalesStatus.DRAFT,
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
