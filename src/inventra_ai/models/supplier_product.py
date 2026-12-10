"""Persistence model for supplier product records."""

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
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from inventra_ai.db.base import Base
from inventra_ai.models.product import Product
from inventra_ai.models.supplier import Supplier


class SupplierProduct(Base):
    __tablename__ = "supplier_products"
    __table_args__ = (
        UniqueConstraint(
            "id", "product_id", "supplier_id", name="uq_supplier_mapping_identity"
        ),
        UniqueConstraint("id", "product_id", name="uq_supplier_products_id_product"),
        UniqueConstraint("supplier_id", "product_id", name="uq_supplier_products_pair"),
        CheckConstraint(
            "purchase_price >= 0 AND purchase_price <> 'NaN'",
            name="ck_supplier_products_price",
        ),
        CheckConstraint(
            "minimum_order_quantity > 0 AND minimum_order_quantity <> 'NaN'",
            name="ck_supplier_products_quantity",
        ),
        CheckConstraint("lead_time_days >= 0", name="ck_supplier_products_lead_time"),
        CheckConstraint(
            "currency IN ('INR', 'USD', 'EUR', 'GBP')",
            name="ck_supplier_products_currency",
        ),
        CheckConstraint(
            "NOT is_preferred OR is_active", name="ck_supplier_products_preferred"
        ),
        Index("ix_supplier_products_supplier_active", "supplier_id", "is_active"),
        Index("ix_supplier_products_product_active", "product_id", "is_active"),
        Index(
            "uq_supplier_products_active_preferred",
            "product_id",
            unique=True,
            postgresql_where=text("is_active AND is_preferred"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    supplier_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "suppliers.id", name="fk_supplier_products_supplier", ondelete="RESTRICT"
        )
    )
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "products.id", name="fk_supplier_products_product", ondelete="RESTRICT"
        )
    )
    supplier_sku: Mapped[str | None] = mapped_column(String(100))
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(
        String(3), default="INR", server_default="INR"
    )
    lead_time_days: Mapped[int]
    minimum_order_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 3), default=Decimal("1"), server_default=text("1")
    )
    is_preferred: Mapped[bool] = mapped_column(default=False, server_default=false())
    supplier: Mapped["Supplier"] = relationship()
    product: Mapped["Product"] = relationship()
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
