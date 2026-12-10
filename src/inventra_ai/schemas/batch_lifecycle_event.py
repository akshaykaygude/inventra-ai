"""Batch history responses and pagination."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from inventra_ai.models.batch_lifecycle_event import BatchEventType
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.schemas.catalog import PageMetadata
from inventra_ai.schemas.product_batch import BatchPage


class BatchEventFilters(BatchPage):
    sort_by: Literal["created_at"] = "created_at"


class BatchLifecycleEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID
    event_type: BatchEventType
    previous_status: BatchStatus | None
    new_status: BatchStatus
    reason: str
    changed_by_admin_id: UUID
    created_at: datetime
    previous_expiry_date: date | None
    corrected_expiry_date: date | None


class PaginatedBatchLifecycleEventResponse(PageMetadata):
    items: list[BatchLifecycleEventResponse]
