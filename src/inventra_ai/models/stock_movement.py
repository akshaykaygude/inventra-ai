"""Immutable balance changes and remaining receipt provenance."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class MovementDirection(StrEnum):
    IN = "IN"
    OUT = "OUT"


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        UniqueConstraint(
            "transaction_id", "position", name="uq_stock_movement_position"
        ),
        ForeignKeyConstraint(
            ["inventory_balance_id", "product_id", "storage_bin_id"],
            [
                "inventory_balances.id",
                "inventory_balances.product_id",
                "inventory_balances.storage_bin_id",
            ],
            name="fk_stock_movement_balance",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["batch_id", "product_id"],
            ["product_batches.id", "product_batches.product_id"],
            name="fk_stock_movement_batch",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "quantity > 0 AND quantity_before >= 0 AND quantity_after >= 0 "
            "AND quantity <> 'NaN' AND quantity_before <> 'NaN' "
            "AND quantity_after <> 'NaN'",
            name="ck_stock_movement_quantities",
        ),
        CheckConstraint(
            "(movement_direction = 'IN' "
            "AND quantity_after = quantity_before + quantity) "
            "OR (movement_direction = 'OUT' "
            "AND quantity_after = quantity_before - quantity)",
            name="ck_stock_movement_arithmetic",
        ),
        Index("ix_stock_movement_balance", "inventory_balance_id"),
        Index("ix_stock_movement_product", "product_id"),
        Index("ix_stock_movement_bin", "storage_bin_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    transaction_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "stock_transactions.id",
            name="fk_stock_movement_transaction",
            ondelete="RESTRICT",
        )
    )
    position: Mapped[int]
    inventory_balance_id: Mapped[UUID]
    product_id: Mapped[UUID]
    batch_id: Mapped[UUID | None]
    storage_bin_id: Mapped[UUID]
    movement_direction: Mapped[MovementDirection] = mapped_column(
        Enum(
            MovementDirection,
            native_enum=False,
            create_constraint=True,
            length=3,
            name="ck_stock_direction",
        )
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3))
    quantity_before: Mapped[Decimal] = mapped_column(Numeric(18, 3))
    quantity_after: Mapped[Decimal] = mapped_column(Numeric(18, 3))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class StockReceiptLayer(Base):
    __tablename__ = "stock_receipt_layers"
    __table_args__ = (
        CheckConstraint(
            "quantity_remaining >= 0 AND quantity_remaining <> 'NaN'",
            name="ck_stock_receipt_layer_quantity",
        ),
        Index("ix_stock_receipt_layer_origin", "origin_movement_id"),
    )

    balance_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "inventory_balances.id", name="fk_stock_layer_balance", ondelete="RESTRICT"
        ),
        primary_key=True,
    )
    origin_movement_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "stock_movements.id", name="fk_stock_layer_origin", ondelete="RESTRICT"
        ),
        primary_key=True,
    )
    quantity_remaining: Mapped[Decimal] = mapped_column(Numeric(18, 3))
