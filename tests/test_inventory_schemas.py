"""Inventory request contracts and canonical idempotency fingerprints."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from inventra_ai.schemas.reorder_policy import ReorderPolicyCreate
from inventra_ai.schemas.stock_transaction import (
    StockInRequest,
    StockOutRequest,
    StockTransferRequest,
)
from inventra_ai.services.stock_transaction import request_fingerprint


@pytest.mark.parametrize(
    "quantity",
    [
        0,
        -1,
        "NaN",
        "Infinity",
        "0.0001",
        "1000000000000000.000",
        1.5,
        True,
    ],
)
def test_reject_invalid_quantities(quantity):
    with pytest.raises(ValidationError):
        StockInRequest(
            product_id=uuid4(),
            storage_bin_id=uuid4(),
            reason="Receipt",
            quantity=quantity,
        )


def test_canonical_request_and_unknown_fields():
    body = {"product_id": uuid4(), "storage_bin_id": uuid4(), "reason": " Count "}
    first = StockInRequest(**body, quantity=1)
    second = StockInRequest(
        **body, quantity="1.000", batch_id=None, controlled_quarantine=False
    )
    assert request_fingerprint(first) == request_fingerprint(second)
    assert first.model_dump(mode="json")["quantity"] == "1.000"
    with pytest.raises(ValidationError):
        StockInRequest(**body, quantity=1, quantity_before=0)


def test_issue_selection_and_transfer_validation():
    product_id, bin_id = uuid4(), uuid4()
    body = {"product_id": product_id, "quantity": "1", "reason": "Count"}
    with pytest.raises(ValidationError):
        StockOutRequest(**body)
    with pytest.raises(ValidationError):
        StockOutRequest(**body, storage_bin_id=bin_id, warehouse_id=uuid4())
    with pytest.raises(ValidationError):
        StockTransferRequest(**body, source_bin_id=bin_id, destination_bin_id=bin_id)


@pytest.mark.parametrize(
    "minimum,reorder,maximum", [("4", "3", None), ("0", "4", "3"), ("-1", "0", "2")]
)
def test_threshold_order(minimum, reorder, maximum):
    with pytest.raises(ValidationError):
        ReorderPolicyCreate(
            product_id=uuid4(),
            warehouse_id=uuid4(),
            minimum_stock=minimum,
            reorder_point=reorder,
            maximum_stock=maximum,
        )
