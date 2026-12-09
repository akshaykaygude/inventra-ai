"""Persistence model for storage zones."""

from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from inventra_ai.db.base import Base
from inventra_ai.models.location import LocationFields
from inventra_ai.models.warehouse import Warehouse

if TYPE_CHECKING:
    from inventra_ai.models.storage_bin import StorageBin


class StorageZone(LocationFields, Base):
    __tablename__ = "storage_zones"
    __table_args__ = (
        CheckConstraint(
            "code ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_storage_zones_code"
        ),
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_storage_zones_name"),
        UniqueConstraint(
            "warehouse_id", "code", name="uq_storage_zones_warehouse_code"
        ),
        CheckConstraint(
            "storage_type IN ('GENERAL', 'AMBIENT', 'REFRIGERATED', 'FROZEN', "
            "'QUARANTINE', 'DAMAGED', 'RETURNS')",
            name="ck_storage_zones_type",
        ),
        CheckConstraint(
            "(min_temperature_c IS NULL AND max_temperature_c IS NULL "
            "AND storage_type NOT IN ('REFRIGERATED', 'FROZEN')) OR "
            "(min_temperature_c IS NOT NULL AND max_temperature_c IS NOT NULL "
            "AND min_temperature_c >= -273.15 AND max_temperature_c <= 9999.99 "
            "AND min_temperature_c <= max_temperature_c)",
            name="ck_storage_zones_temperature",
        ),
        Index("ix_storage_zones_warehouse_active", "warehouse_id", "is_active"),
    )

    warehouse_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "warehouses.id", name="fk_storage_zones_warehouse", ondelete="RESTRICT"
        )
    )
    storage_type: Mapped[str] = mapped_column(String(30))
    min_temperature_c: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    max_temperature_c: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    warehouse: Mapped[Warehouse] = relationship(back_populates="zones")
    bins: Mapped[list["StorageBin"]] = relationship(
        back_populates="zone", passive_deletes="all"
    )
