"""Immutable sales dispatch stock links."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class SalesDispatchItem(Base):
    __tablename__ = "sales_dispatch_items"
    __table_args__ = (
        UniqueConstraint("stock_transaction_id", name="uq_dispatch_stock_link"),
        Index("ix_dispatch_items_header", "sales_dispatch_id"),
        Index("ix_dispatch_items_order_item", "sales_order_item_id"),
        ForeignKeyConstraint(
            ["sales_dispatch_id", "sales_order_id"],
            ["sales_dispatches.id", "sales_dispatches.sales_order_id"],
            name="fk_dispatch_line_header",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["sales_order_item_id", "sales_order_id", "product_id"],
            [
                "sales_order_items.id",
                "sales_order_items.sales_order_id",
                "sales_order_items.product_id",
            ],
            name="fk_dispatch_line_order_item",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "dispatched_quantity > 0 AND dispatched_quantity <> 'NaN'",
            name="ck_dispatch_line_quantity",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    sales_dispatch_id: Mapped[UUID]
    sales_order_id: Mapped[UUID]
    sales_order_item_id: Mapped[UUID]
    product_id: Mapped[UUID]

    stock_transaction_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "stock_transactions.id",
            name="fk_dispatch_line_stock_transaction",
            ondelete="RESTRICT",
        )
    )
    dispatched_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
