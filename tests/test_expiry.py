"""Expiry boundaries and batch request contracts."""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from inventra_ai.core.config import Settings
from inventra_ai.db.session import DatabaseUnavailable
from inventra_ai.schemas.expiry import ExpiryPolicyUpdate
from inventra_ai.schemas.product_batch import (
    BatchExpiryCorrection,
    BatchFilters,
    BatchLifecycleTransition,
    ProductBatchCreate,
    ProductBatchUpdate,
)
from inventra_ai.services.expiry import business_date, classify_expiry


@pytest.mark.parametrize(
    ("expiry", "status", "days"),
    [
        (None, "NOT_APPLICABLE", None),
        (date(2024, 2, 28), "EXPIRED", -1),
        (date(2024, 2, 29), "CRITICAL", 0),
        (date(2024, 3, 30), "CRITICAL", 30),
        (date(2024, 3, 31), "NEAR_EXPIRY", 31),
        (date(2024, 5, 29), "NEAR_EXPIRY", 90),
        (date(2024, 5, 30), "VALID", 91),
    ],
)
def test_expiry_boundaries(expiry, status, days):
    assert classify_expiry(expiry, date(2024, 2, 29), requires_tracking=False) == (
        status,
        days,
    )


def test_required_expiry_is_data_integrity_failure():
    with pytest.raises(DatabaseUnavailable):
        classify_expiry(None, date(2024, 2, 29), requires_tracking=True)


def test_business_date_crosses_local_midnight():
    instant = datetime(2024, 2, 28, 18, 30, tzinfo=UTC)
    assert business_date("Asia/Kolkata", now=instant) == date(2024, 2, 29)
    assert business_date("America/New_York", now=instant) == date(2024, 2, 28)
    with pytest.raises(ValidationError):
        Settings(business_timezone="Inventra/Invalid")


@pytest.mark.parametrize(("near", "critical"), [(-1, 0), (1, -1), (1, 2), (3651, 10)])
def test_policy_threshold_limits(near, critical):
    with pytest.raises(ValidationError):
        ExpiryPolicyUpdate(near_expiry_days=near, critical_expiry_days=critical)


def test_batch_number_and_optional_fields():
    data = ProductBatchCreate(
        batch_number=" 000a/%-ß ", supplier_batch_number=" 001a/B "
    )
    assert data.batch_number == "000A/%-ß"
    assert data.supplier_batch_number == "001a/B"
    assert ProductBatchUpdate().model_dump(exclude_unset=True) == {}
    assert ProductBatchUpdate(notes=None).model_dump(exclude_unset=True) == {
        "notes": None
    }


@pytest.mark.parametrize(
    ("schema", "values"),
    [
        (ProductBatchCreate, {"batch_number": " "}),
        (ProductBatchCreate, {"batch_number": "A" * 101}),
        (ProductBatchCreate, {"batch_number": "A\x00"}),
        (ProductBatchCreate, {"batch_number": "A", "supplier_product_id": "bad"}),
        (ProductBatchCreate, {"batch_number": "A", "expiry_date": "2023-02-29"}),
        (
            ProductBatchCreate,
            {"batch_number": "A", "expiry_date": "2024-02-29T00:00:00"},
        ),
        (ProductBatchCreate, {"batch_number": "A", "expiry_date": 0}),
        (
            ProductBatchCreate,
            {
                "batch_number": "A",
                "expiry_date": "2024-01-01",
                "manufacturing_date": "2024-01-02",
            },
        ),
        (ProductBatchUpdate, {"batch_number": "B"}),
        (ProductBatchUpdate, {"product_id": uuid4()}),
        (ProductBatchUpdate, {"supplier_product_id": None}),
        (ProductBatchUpdate, {"lifecycle_status": "ARCHIVED"}),
        (ProductBatchUpdate, {"expiry_date": None}),
        (BatchExpiryCorrection, {"reason": "Missing corrected value"}),
        (BatchLifecycleTransition, {"reason": "   "}),
        (
            BatchFilters,
            {
                "manufacturing_date_from": "2024-03-01",
                "manufacturing_date_to": "2024-02-29",
            },
        ),
    ],
)
def test_reject_invalid_batch_requests(schema, values):
    with pytest.raises(ValidationError):
        schema(**values)
