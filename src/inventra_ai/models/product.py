"""Product master persistence model."""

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
    Text,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from inventra_ai.db.base import Base
from inventra_ai.models.category import Category


class Product(Base):
    """A catalog item with pricing and an expiry tracking preference."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("sku", name="uq_products_sku"),
        UniqueConstraint("barcode", name="uq_products_barcode"),
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_products_name"),
        CheckConstraint("sku ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_products_sku"),
        CheckConstraint("barcode ~ '^[0-9]+$'", name="ck_products_barcode"),
        CheckConstraint(
            "cost_price >= 0 AND cost_price <> 'NaN' "
            "AND selling_price >= 0 AND selling_price <> 'NaN'",
            name="ck_products_prices",
        ),
        CheckConstraint(
            "currency IN ('INR', 'USD', 'EUR', 'GBP')", name="ck_products_currency"
        ),
        CheckConstraint(
            "unit_of_measure IN ('each', 'box', 'pack', 'strip', 'bottle', 'vial', "
            "'tablet', 'capsule', 'g', 'kg', 'ml', 'l')",
            name="ck_products_unit",
        ),
        Index("ix_products_category_active", "category_id", "is_active"),
        Index("ix_products_selling_price", "selling_price"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("categories.id", name="fk_products_category", ondelete="RESTRICT")
    )
    name: Mapped[str] = mapped_column(String(255))
    sku: Mapped[str] = mapped_column(String(100))
    barcode: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    brand: Mapped[str | None] = mapped_column(String(150))
    unit_of_measure: Mapped[str] = mapped_column(String(30))
    cost_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    selling_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(
        String(3), default="INR", server_default="INR"
    )
    requires_expiry_tracking: Mapped[bool] = mapped_column(
        default=False, server_default=false()
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    category: Mapped[Category] = relationship(back_populates="products")
