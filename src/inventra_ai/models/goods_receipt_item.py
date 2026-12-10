"""Immutable goods receipt stock links."""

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


class GoodsReceiptItem(Base):
    __tablename__ = "goods_receipt_items"
    __table_args__ = (
        UniqueConstraint("stock_transaction_id", name="uq_receipt_stock_link"),
        Index("ix_receipt_items_header", "goods_receipt_id"),
        Index("ix_receipt_items_order_item", "purchase_order_item_id"),
        ForeignKeyConstraint(
            ["goods_receipt_id", "purchase_order_id"],
            ["goods_receipts.id", "goods_receipts.purchase_order_id"],
            name="fk_receipt_line_header",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["purchase_order_item_id", "purchase_order_id", "product_id"],
            [
                "purchase_order_items.id",
                "purchase_order_items.purchase_order_id",
                "purchase_order_items.product_id",
            ],
            name="fk_receipt_line_order_item",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["batch_id", "product_id"],
            ["product_batches.id", "product_batches.product_id"],
            name="fk_receipt_line_batch",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "received_quantity > 0 AND received_quantity <> 'NaN'",
            name="ck_receipt_line_quantity",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    goods_receipt_id: Mapped[UUID]
    purchase_order_id: Mapped[UUID]
    purchase_order_item_id: Mapped[UUID]
    product_id: Mapped[UUID]
    batch_id: Mapped[UUID | None]
    storage_bin_id: Mapped[UUID] = mapped_column(
        ForeignKey("storage_bins.id", name="fk_receipt_line_bin", ondelete="RESTRICT")
    )
    stock_transaction_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "stock_transactions.id",
            name="fk_receipt_line_stock_transaction",
            ondelete="RESTRICT",
        )
    )
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
