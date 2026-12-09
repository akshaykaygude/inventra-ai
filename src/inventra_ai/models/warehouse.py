"""Persistence model for warehouses."""

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from inventra_ai.db.base import Base
from inventra_ai.models.location import LocationFields

if TYPE_CHECKING:
    from inventra_ai.models.storage_zone import StorageZone


class Warehouse(LocationFields, Base):
    __tablename__ = "warehouses"
    __table_args__ = (
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_warehouses_code"),
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_warehouses_name"),
        UniqueConstraint("code", name="uq_warehouses_code"),
        CheckConstraint("country ~ '^[A-Z]{2}$'", name="ck_warehouses_country"),
        CheckConstraint(
            "address_line_1 ~ '[^[:space:]]' AND city ~ '[^[:space:]]'",
            name="ck_warehouses_address",
        ),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL "
            "AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="ck_warehouses_coordinates",
        ),
        Index("ix_warehouses_country", "country"),
    )

    address_line_1: Mapped[str] = mapped_column(String(255))
    address_line_2: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(2), default="IN", server_default="IN")
    postal_code: Mapped[str | None] = mapped_column(String(20))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    zones: Mapped[list["StorageZone"]] = relationship(
        back_populates="warehouse", passive_deletes="all"
    )
