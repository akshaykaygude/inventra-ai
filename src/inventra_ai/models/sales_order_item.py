"""Sales order line and confirmed snapshots."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class SalesOrderItem(Base):
    __tablename__ = "sales_order_items"
    __table_args__ = (
        UniqueConstraint("sales_order_id", "product_id", name="uq_sales_item_product"),
        UniqueConstraint(
            "id", "sales_order_id", "product_id", name="uq_sales_item_identity"
        ),
        CheckConstraint(
            "ordered_quantity > 0 AND ordered_quantity <> 'NaN' AND "
            "fulfilled_quantity >= 0 AND fulfilled_quantity <= ordered_quantity",
            name="ck_sales_item_quantity",
        ),
        CheckConstraint(
            "unit_selling_price >= 0 AND unit_selling_price <> 'NaN'",
            name="ck_sales_item_price",
        ),
        Index("ix_sales_item_product", "product_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    sales_order_id: Mapped[UUID] = mapped_column(
        ForeignKey("sales_orders.id", name="fk_sales_item_order", ondelete="RESTRICT")
    )
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", name="fk_sales_item_product", ondelete="RESTRICT")
    )
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3))
    fulfilled_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 3), default=Decimal(0), server_default=text("0")
    )
    unit_selling_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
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
