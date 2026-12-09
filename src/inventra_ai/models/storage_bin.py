"""Persistence model for storage bins."""

from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from inventra_ai.db.base import Base
from inventra_ai.models.location import LocationFields
from inventra_ai.models.storage_zone import StorageZone


class StorageBin(LocationFields, Base):
    __tablename__ = "storage_bins"
    __table_args__ = (
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_storage_bins_code"),
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_storage_bins_name"),
        UniqueConstraint("zone_id", "code", name="uq_storage_bins_zone_code"),
        Index("ix_storage_bins_zone_active", "zone_id", "is_active"),
    )

    zone_id: Mapped[UUID] = mapped_column(
        ForeignKey("storage_zones.id", name="fk_storage_bins_zone", ondelete="RESTRICT")
    )
    aisle: Mapped[str | None] = mapped_column(String(50))
    rack: Mapped[str | None] = mapped_column(String(50))
    shelf: Mapped[str | None] = mapped_column(String(50))
    zone: Mapped[StorageZone] = relationship(back_populates="bins")

    @property
    def location_identifier(self) -> str:
        """Compose the stable warehouse, zone and bin codes."""
        return f"{self.zone.warehouse.code}/{self.zone.code}/{self.code}"
