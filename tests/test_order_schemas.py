"""Order validation and deterministic Decimal totals."""

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from inventra_ai.schemas.customer import CustomerCreate, CustomerUpdate
from inventra_ai.schemas.goods_receipt import GoodsReceiptLine
from inventra_ai.schemas.orders import line_value
from inventra_ai.schemas.purchase_order import (
    PurchaseOrderItemCreate,
    PurchaseOrderUpdate,
)
from inventra_ai.schemas.sales_order import SalesOrderFilters, SalesOrderItemCreate


def test_money_rounds_half_up():
    assert line_value(Decimal("1.01"), Decimal("0.500")) == Decimal("0.51")


def test_customer_normalizes_code_and_preserves_phone_zeroes():
    customer = CustomerCreate(
        code=" shop-01 ",
        name="Example",
        customer_type="BUSINESS",
        country=" in ",
        phone="00123",
        gstin="27abcde1234f1z5",
    )
    assert (customer.code, customer.country, customer.gstin, customer.phone) == (
        "SHOP-01",
        "IN",
        "27ABCDE1234F1Z5",
        "00123",
    )


@pytest.mark.parametrize(
    ("schema", "payload"),
    [
        (CustomerUpdate, {"code": "OTHER"}),
        (CustomerUpdate, {"name": None}),
        (CustomerUpdate, {"email": "invalid"}),
        (PurchaseOrderUpdate, {"status": "RECEIVED"}),
        (PurchaseOrderUpdate, {"order_date": None}),
        (PurchaseOrderUpdate, {"order_date": "2024-01-01T00:00:00"}),
        (
            PurchaseOrderItemCreate,
            {
                "product_id": uuid4(),
                "supplier_product_id": uuid4(),
                "ordered_quantity": "1.0001",
            },
        ),
        (
            PurchaseOrderItemCreate,
            {
                "product_id": uuid4(),
                "supplier_product_id": uuid4(),
                "ordered_quantity": "1",
                "received_quantity": "1",
            },
        ),
        (
            SalesOrderItemCreate,
            {"product_id": uuid4(), "ordered_quantity": 1, "unit_selling_price": 0.1},
        ),
        (
            SalesOrderItemCreate,
            {"product_id": uuid4(), "ordered_quantity": 1, "line_total": "4"},
        ),
        (SalesOrderFilters, {"date_from": "2025-01-01", "date_to": "2024-01-01"}),
        (
            GoodsReceiptLine,
            {
                "purchase_order_item_id": uuid4(),
                "storage_bin_id": uuid4(),
                "received_quantity": "1",
                "batch_id": uuid4(),
                "new_batch": {"batch_number": "DUP"},
            },
        ),
    ],
)
def test_invalid_inputs(schema, payload):
    with pytest.raises(ValidationError):
        schema(**payload)
