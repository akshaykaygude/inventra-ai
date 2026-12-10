"""Physical stock per product, batch and bin."""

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
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class InventoryBalance(Base):
    __tablename__ = "inventory_balances"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "batch_id",
            "storage_bin_id",
            name="uq_inventory_balance_scope",
            postgresql_nulls_not_distinct=True,
        ),
        UniqueConstraint(
            "id", "product_id", "storage_bin_id", name="uq_inventory_balance_identity"
        ),
        ForeignKeyConstraint(
            ["batch_id", "product_id"],
            ["product_batches.id", "product_batches.product_id"],
            name="fk_inventory_balance_batch",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "quantity_on_hand >= 0 AND quantity_on_hand <> 'NaN'",
            name="ck_inventory_balance_quantity",
        ),
        Index("ix_inventory_balance_bin", "storage_bin_id"),
        Index("ix_inventory_balance_batch", "batch_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "products.id", name="fk_inventory_balance_product", ondelete="RESTRICT"
        )
    )
    batch_id: Mapped[UUID | None]
    storage_bin_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "storage_bins.id", name="fk_inventory_balance_bin", ondelete="RESTRICT"
        )
    )
    quantity_on_hand: Mapped[Decimal] = mapped_column(
        Numeric(18, 3), default=Decimal("0"), server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        onupdate=func.clock_timestamp(),
    )
