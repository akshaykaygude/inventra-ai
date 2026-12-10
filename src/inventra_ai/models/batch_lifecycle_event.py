"""Append-only batch lifecycle and expiry correction history."""

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from inventra_ai.db.base import Base
from inventra_ai.models.product_batch import BatchStatus


class BatchEventType(StrEnum):
    CREATED = "CREATED"
    TRANSITION = "TRANSITION"
    EXPIRY_CORRECTION = "EXPIRY_CORRECTION"


class BatchLifecycleEvent(Base):
    __tablename__ = "batch_lifecycle_events"
    __table_args__ = (
        Index("ix_batch_events_batch_created", "batch_id", "created_at", "id"),
        CheckConstraint(
            "reason ~ '[^[:space:]]'",
            name="ck_batch_events_reason",
        ),
        CheckConstraint(
            "(event_type = 'CREATED' AND previous_status IS NULL "
            "AND new_status = 'ACTIVE' AND previous_expiry_date IS NULL "
            "AND corrected_expiry_date IS NULL) OR "
            "(event_type = 'TRANSITION' AND previous_status IS NOT NULL "
            "AND ((previous_status = 'ACTIVE' AND new_status IN "
            "('QUARANTINED', 'RECALLED', 'ARCHIVED')) OR "
            "(previous_status = 'QUARANTINED' AND new_status IN "
            "('ACTIVE', 'RECALLED', 'ARCHIVED'))) "
            "AND previous_expiry_date IS NULL AND corrected_expiry_date IS NULL) OR "
            "(event_type = 'EXPIRY_CORRECTION' AND previous_status IS NOT NULL "
            "AND previous_status = new_status "
            "AND new_status IN ('ACTIVE', 'QUARANTINED') "
            "AND previous_expiry_date IS DISTINCT FROM corrected_expiry_date)",
            name="ck_batch_events_payload",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "product_batches.id", name="fk_batch_events_batch", ondelete="RESTRICT"
        )
    )
    changed_by_admin_id: Mapped[UUID] = mapped_column(
        ForeignKey("admins.id", name="fk_batch_events_admin", ondelete="RESTRICT")
    )
    event_type: Mapped[BatchEventType] = mapped_column(
        Enum(
            BatchEventType,
            native_enum=False,
            create_constraint=True,
            name="ck_batch_events_type",
            length=30,
        )
    )
    previous_status: Mapped[BatchStatus | None] = mapped_column(
        Enum(
            BatchStatus,
            native_enum=False,
            create_constraint=True,
            name="ck_batch_events_previous",
            length=30,
        )
    )
    new_status: Mapped[BatchStatus] = mapped_column(
        Enum(
            BatchStatus,
            native_enum=False,
            create_constraint=True,
            name="ck_batch_events_new",
            length=30,
        )
    )
    reason: Mapped[str] = mapped_column(Text)
    previous_expiry_date: Mapped[date | None]
    corrected_expiry_date: Mapped[date | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
