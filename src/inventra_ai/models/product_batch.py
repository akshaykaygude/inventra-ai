"""Product batch master data."""

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from inventra_ai.db.base import Base
from inventra_ai.models.product import Product
from inventra_ai.models.supplier_product import SupplierProduct


class BatchStatus(StrEnum):
    ACTIVE = "ACTIVE"
    QUARANTINED = "QUARANTINED"
    RECALLED = "RECALLED"
    ARCHIVED = "ARCHIVED"


class ProductBatch(Base):
    __tablename__ = "product_batches"
    __table_args__ = (
        UniqueConstraint("id", "product_id", name="uq_product_batch_identity"),
        UniqueConstraint(
            "product_id", "batch_number", name="uq_product_batches_number"
        ),
        ForeignKeyConstraint(
            ["supplier_product_id", "product_id"],
            ["supplier_products.id", "supplier_products.product_id"],
            name="fk_product_batches_supplier_product",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "batch_number ~ '[^[:space:]]' AND batch_number !~ "
            "'^[[:space:]]|[[:space:]]$' AND batch_number = translate(batch_number, "
            "'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')",
            name="ck_product_batches_number",
        ),
        CheckConstraint(
            "manufacturing_date <= expiry_date",
            name="ck_product_batches_dates",
        ),
        Index("ix_product_batches_product_status", "product_id", "lifecycle_status"),
        Index("ix_product_batches_status_expiry", "lifecycle_status", "expiry_date"),
        Index("ix_product_batches_expiry", "expiry_date"),
        Index("ix_product_batches_supplier_product", "supplier_product_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "products.id", name="fk_product_batches_product", ondelete="RESTRICT"
        )
    )
    supplier_product_id: Mapped[UUID | None]
    batch_number: Mapped[str] = mapped_column(String(100))
    supplier_batch_number: Mapped[str | None] = mapped_column(String(100))
    manufacturing_date: Mapped[date | None]
    expiry_date: Mapped[date | None]
    notes: Mapped[str | None] = mapped_column(Text)
    lifecycle_status: Mapped[BatchStatus] = mapped_column(
        Enum(
            BatchStatus,
            native_enum=False,
            create_constraint=True,
            length=30,
            name="ck_product_batches_status",
        ),
        default=BatchStatus.ACTIVE,
        server_default=BatchStatus.ACTIVE,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    product: Mapped[Product] = relationship(foreign_keys=[product_id])
    supplier_product: Mapped[SupplierProduct | None] = relationship(viewonly=True)
