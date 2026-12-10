"""Business dates, deterministic expiry calculations and effective policies."""

from datetime import UTC, date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from inventra_ai.db.session import DatabaseUnavailable
from inventra_ai.models import ExpiryPolicy
from inventra_ai.models.expiry_policy import DEFAULT_CRITICAL_DAYS, DEFAULT_NEAR_DAYS
from inventra_ai.models.product_batch import BatchStatus
from inventra_ai.repositories import expiry_policy, product_batch
from inventra_ai.schemas.expiry import (
    ExpiryPolicyResponse,
    ExpiryPolicyUpdate,
    ExpirySummaryResponse,
)
from inventra_ai.schemas.product_batch import BatchCriteria, ExpiryStatus
from inventra_ai.services.catalog import catalog_write
from inventra_ai.services.product import get_product


def business_date(timezone_name: str, *, now: datetime | None = None) -> date:
    instant = datetime.now(UTC) if now is None else now
    if instant.utcoffset() is None:
        raise ValueError("Business date requires a timezone-aware instant")
    return instant.astimezone(ZoneInfo(timezone_name)).date()


def classify_expiry(
    expiry_date: date | None,
    as_of_date: date,
    *,
    requires_tracking: bool,
    near_days: int = DEFAULT_NEAR_DAYS,
    critical_days: int = DEFAULT_CRITICAL_DAYS,
) -> tuple[ExpiryStatus, int | None]:
    if expiry_date is None:
        if requires_tracking:
            raise DatabaseUnavailable("A tracked batch is missing its expiry date")
        return ExpiryStatus.NOT_APPLICABLE, None
    days = (expiry_date - as_of_date).days
    if days < 0:
        return ExpiryStatus.EXPIRED, days
    if days <= critical_days:
        return ExpiryStatus.CRITICAL, days
    if days <= near_days:
        return ExpiryStatus.NEAR_EXPIRY, days
    return ExpiryStatus.VALID, days


def _policy_response(
    policy: ExpiryPolicy | None, product_id: UUID | None
) -> ExpiryPolicyResponse:
    if policy is None:
        return ExpiryPolicyResponse(
            id=None,
            product_id=product_id,
            source="DEFAULT",
            near_expiry_days=DEFAULT_NEAR_DAYS,
            critical_expiry_days=DEFAULT_CRITICAL_DAYS,
            created_at=None,
            updated_at=None,
        )
    return ExpiryPolicyResponse(
        id=policy.id,
        product_id=product_id,
        source="GLOBAL" if policy.product_id is None else "PRODUCT",
        near_expiry_days=policy.near_expiry_days,
        critical_expiry_days=policy.critical_expiry_days,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
    )


def get_policy(session: Session, product_id: UUID | None) -> ExpiryPolicyResponse:
    if product_id is not None:
        get_product(session, product_id)
    return _policy_response(
        expiry_policy.get_effective(session, product_id), product_id
    )


def put_policy(
    session: Session, product_id: UUID | None, data: ExpiryPolicyUpdate
) -> ExpiryPolicyResponse:
    with catalog_write(session):
        if product_id is not None:
            get_product(session, product_id, lock=True)
        return _policy_response(
            expiry_policy.upsert(session, product_id, data), product_id
        )


def delete_policy(session: Session, product_id: UUID) -> None:
    with catalog_write(session):
        get_product(session, product_id, lock=True)
        expiry_policy.remove_override(session, product_id)


def summarize(
    session: Session, as_of: date, filters: BatchCriteria
) -> ExpirySummaryResponse:
    by_expiry = dict.fromkeys(ExpiryStatus, 0)
    by_lifecycle = dict.fromkeys(BatchStatus, 0)
    for expiry, lifecycle, count in product_batch.expiry_counts(
        session, as_of, filters
    ):
        if expiry is None:
            raise DatabaseUnavailable("A tracked batch is missing its expiry date")
        by_expiry[ExpiryStatus(expiry)] += count
        by_lifecycle[BatchStatus(lifecycle)] += count
    return ExpirySummaryResponse(
        as_of_date=as_of,
        total_batches=sum(by_expiry.values()),
        valid_batches=by_expiry[ExpiryStatus.VALID],
        near_expiry_batches=by_expiry[ExpiryStatus.NEAR_EXPIRY],
        critical_batches=by_expiry[ExpiryStatus.CRITICAL],
        expired_batches=by_expiry[ExpiryStatus.EXPIRED],
        non_expiring_batches=by_expiry[ExpiryStatus.NOT_APPLICABLE],
        lifecycle_counts=by_lifecycle,
    )
