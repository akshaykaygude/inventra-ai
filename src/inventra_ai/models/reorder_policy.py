"""Manual warehouse-specific reorder thresholds."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base


class ReorderPolicy(Base):
    __tablename__ = "reorder_policies"
    __table_args__ = (
        UniqueConstraint("product_id", "warehouse_id", name="uq_reorder_policy_scope"),
        CheckConstraint(
            "minimum_stock >= 0 AND minimum_stock <= reorder_point "
            "AND minimum_stock <> 'NaN' AND reorder_point <> 'NaN' "
            "AND (maximum_stock IS NULL OR "
            "(reorder_point <= maximum_stock AND maximum_stock <> 'NaN'))",
            name="ck_reorder_policy_thresholds",
        ),
        Index("ix_reorder_policy_warehouse_active", "warehouse_id", "is_active"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", name="fk_reorder_policy_product", ondelete="RESTRICT")
    )
    warehouse_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "warehouses.id", name="fk_reorder_policy_warehouse", ondelete="RESTRICT"
        )
    )
    minimum_stock: Mapped[Decimal] = mapped_column(Numeric(18, 3))
    reorder_point: Mapped[Decimal] = mapped_column(Numeric(18, 3))
    maximum_stock: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        onupdate=func.clock_timestamp(),
    )
