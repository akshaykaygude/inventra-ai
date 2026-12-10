"""Purchase order line and confirmed snapshots."""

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
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"
    __table_args__ = (
        UniqueConstraint(
            "purchase_order_id", "product_id", name="uq_purchase_item_product"
        ),
        UniqueConstraint(
            "id", "purchase_order_id", "product_id", name="uq_purchase_item_identity"
        ),
        CheckConstraint(
            "ordered_quantity > 0 AND ordered_quantity <> 'NaN' AND "
            "received_quantity >= 0 AND received_quantity <= ordered_quantity",
            name="ck_purchase_item_quantity",
        ),
        CheckConstraint(
            "unit_purchase_price >= 0 AND unit_purchase_price <> 'NaN'",
            name="ck_purchase_item_price",
        ),
        Index("ix_purchase_item_product", "product_id"),
        Index("ix_purchase_item_mapping", "supplier_product_id"),
        ForeignKeyConstraint(
            ["purchase_order_id", "supplier_id"],
            ["purchase_orders.id", "purchase_orders.supplier_id"],
            name="fk_purchase_item_order_supplier",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["supplier_product_id", "product_id", "supplier_id"],
            [
                "supplier_products.id",
                "supplier_products.product_id",
                "supplier_products.supplier_id",
            ],
            name="fk_purchase_item_mapping",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    purchase_order_id: Mapped[UUID]
    supplier_id: Mapped[UUID]
    supplier_product_id: Mapped[UUID]
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", name="fk_purchase_item_product", ondelete="RESTRICT")
    )
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3))
    received_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 3), default=Decimal(0), server_default=text("0")
    )
    unit_purchase_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    price_overridden: Mapped[bool] = mapped_column(
        default=False, server_default=text("false")
    )
    unit_of_measure: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        onupdate=func.clock_timestamp(),
    )
