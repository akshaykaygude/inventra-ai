"""Supplier input validation independent of PostgreSQL."""

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from inventra_ai.schemas.supplier import SupplierCreate, SupplierUpdate
from inventra_ai.schemas.supplier_contact import SupplierContactUpdate
from inventra_ai.schemas.supplier_product import (
    SupplierProductCreate,
    SupplierProductUpdate,
)

SUPPLIER = {
    "code": " fictional-a ",
    "name": "Fictional % supplies",
    "address_line_1": "1 Example Road",
    "city": "Pune",
    "phone": "001234",
    "postal_code": "000001",
}
TERMS = {"purchase_price": "12.50", "lead_time_days": 3, "supplier_sku": "000-%/Ac"}


def test_supplier_normalization_and_patch_omission():
    supplier = SupplierCreate(
        **(SUPPLIER | {"country": " in ", "gstin": "27abcde1234f1z5"})
    )
    assert (supplier.code, supplier.country, supplier.gstin) == (
        "FICTIONAL-A",
        "IN",
        "27ABCDE1234F1Z5",
    )
    assert (supplier.phone, supplier.postal_code) == ("001234", "000001")
    assert SupplierUpdate().model_dump(exclude_unset=True) == {}
    assert SupplierUpdate(phone=None).model_dump(exclude_unset=True) == {"phone": None}


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " "},
        {"email": "bad"},
        {"website": "ftp://example.com"},
        {"website": "https://"},
        {"gstin": "not-an-id"},
        {"country": "ZZ"},
        {"payment_terms_days": -1},
        {"phone": "abc"},
        {"phone": 123},
    ],
)
def test_invalid_supplier_fields(changes):
    with pytest.raises(ValidationError):
        SupplierCreate(**(SUPPLIER | changes))


@pytest.mark.parametrize(
    ("schema", "changes"),
    [
        (SupplierUpdate, {"code": "NEW"}),
        (SupplierUpdate, {"country": None}),
        (SupplierContactUpdate, {"supplier_id": uuid4()}),
        (SupplierContactUpdate, {"full_name": None}),
        (SupplierProductUpdate, {"product_id": uuid4()}),
        (SupplierProductUpdate, {"purchase_price": None}),
    ],
)
def test_reject_immutable_fields_and_explicit_null(schema, changes):
    with pytest.raises(ValidationError):
        schema(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"purchase_price": "NaN"},
        {"purchase_price": "Infinity"},
        {"purchase_price": "-1"},
        {"purchase_price": "1.001"},
        {"purchase_price": 1.25},
        {"purchase_price": "1000000000000.00"},
        {"minimum_order_quantity": "0"},
        {"minimum_order_quantity": "0.0001"},
        {"minimum_order_quantity": "Infinity"},
        {"minimum_order_quantity": "-1"},
        {"currency": "JPY"},
        {"lead_time_days": -1},
    ],
)
def test_invalid_mapping_terms(changes):
    with pytest.raises(ValidationError):
        SupplierProductCreate(product_id=uuid4(), **(TERMS | changes))


def test_mapping_terms_preserve_exact_values_and_sku():
    mapping = SupplierProductCreate(product_id=uuid4(), **TERMS)
    assert mapping.purchase_price == Decimal("12.50")
    assert mapping.minimum_order_quantity == Decimal("1")
    assert mapping.supplier_sku == "000-%/Ac"
