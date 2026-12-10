"""Global and per-product business thresholds for date-based expiry."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base

DEFAULT_NEAR_DAYS = 90
DEFAULT_CRITICAL_DAYS = 30
MAX_THRESHOLD_DAYS = 3650


class ExpiryPolicy(Base):
    __tablename__ = "expiry_policies"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            name="uq_expiry_policies_product",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            f"critical_expiry_days BETWEEN 0 AND near_expiry_days "
            f"AND near_expiry_days <= {MAX_THRESHOLD_DAYS}",
            name="ck_expiry_policies_thresholds",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    product_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "products.id", name="fk_expiry_policies_product", ondelete="RESTRICT"
        )
    )
    near_expiry_days: Mapped[int] = mapped_column(
        default=DEFAULT_NEAR_DAYS, server_default=text(str(DEFAULT_NEAR_DAYS))
    )
    critical_expiry_days: Mapped[int] = mapped_column(
        default=DEFAULT_CRITICAL_DAYS, server_default=text(str(DEFAULT_CRITICAL_DAYS))
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
