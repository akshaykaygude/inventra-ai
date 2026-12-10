"""Expiry policy, report and FEFO response contracts."""

from datetime import date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from inventra_ai.models.expiry_policy import MAX_THRESHOLD_DAYS
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.schemas.catalog import CatalogInput
from inventra_ai.schemas.product_batch import BatchReference, ProductBatchResponse

Threshold = Annotated[int, Field(ge=0, le=MAX_THRESHOLD_DAYS)]


class ExpiryPolicyUpdate(CatalogInput):
    near_expiry_days: Threshold
    critical_expiry_days: Threshold

    @model_validator(mode="after")
    def validate_thresholds(self) -> Self:
        if self.critical_expiry_days > self.near_expiry_days:
            raise ValueError("Critical threshold must not exceed near-expiry threshold")
        return self


class ExpiryPolicyResponse(ExpiryPolicyUpdate):
    id: UUID | None
    product_id: UUID | None
    source: Literal["PRODUCT", "GLOBAL", "DEFAULT"]
    created_at: datetime | None
    updated_at: datetime | None


class ExpirySummaryResponse(CatalogInput):
    as_of_date: date
    total_batches: int
    valid_batches: int
    near_expiry_batches: int
    critical_batches: int
    expired_batches: int
    non_expiring_batches: int
    lifecycle_counts: dict[BatchStatus, int]


class FEFOFilters(BatchReference):
    limit: int = Field(default=20, ge=1, le=100)


class FEFOCandidateResponse(ProductBatchResponse):
    expiry_date: date
    days_until_expiry: int


class FEFOResponse(CatalogInput):
    as_of_date: date
    product_id: UUID
    items: list[FEFOCandidateResponse]
