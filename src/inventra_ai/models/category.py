"""Product category persistence model."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from inventra_ai.db.base import Base

if TYPE_CHECKING:
    from inventra_ai.models.product import Product


class Category(Base):
    """A named group of products."""

    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint(
            "name ~ '[^[:space:]]' AND name = btrim(name)",
            name="ck_categories_name",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    products: Mapped[list["Product"]] = relationship(
        back_populates="category", passive_deletes="all"
    )


Index("uq_categories_name_ci", func.lower(Category.name), unique=True)
