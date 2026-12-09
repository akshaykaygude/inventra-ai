"""Catalog validation without a database."""

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from inventra_ai.schemas.catalog import PageFilters
from inventra_ai.schemas.category import CategoryCreate, CategoryUpdate
from inventra_ai.schemas.product import ProductCreate, ProductFilters, ProductUpdate


def test_category_validation_and_patch() -> None:
    assert CategoryCreate(name=" Test ").name == "Test"
    assert CategoryUpdate().model_dump(exclude_unset=True) == {}
    assert CategoryUpdate(description=None).model_dump(exclude_unset=True) == {
        "description": None,
    }
    for body in ({"name": ""}, {"name": " \t"}, {"name": "x" * 151}, {"id": uuid4()}):
        with pytest.raises(ValidationError):
            CategoryCreate.model_validate(body)
    with pytest.raises(ValidationError):
        CategoryUpdate(name=None)


def test_product_normalization_and_price_precision() -> None:
    product = ProductCreate(
        name=" Item ",
        sku=" sku-1 ",
        barcode="0012",
        unit_of_measure="box",
        category_id=uuid4(),
        cost_price="50.25",
        selling_price="49.00",
    )
    assert product.sku == "SKU-1"
    assert product.barcode == "0012"
    assert product.selling_price == Decimal("49.00")
    assert product.currency == "INR"
    assert ProductUpdate(barcode=None).model_dump(exclude_unset=True) == {
        "barcode": None,
    }


@pytest.mark.parametrize(
    "fields",
    [
        {"selling_price": "-1"},
        {"selling_price": "0.001"},
        {"selling_price": "1000000000000.00"},
        {"selling_price": "NaN"},
        {"selling_price": 2.25},
        {"selling_price": None},
        {"id": uuid4()},
        {"unit_of_measure": "pallet"},
        {"currency": "XYZ"},
        {"barcode": 12},
        {"barcode": "AB12"},
        {"sku": "abc/123"},
        {"category_id": "bad"},
    ],
)
def test_product_rejects_invalid_fields(fields: dict) -> None:
    with pytest.raises(ValidationError):
        ProductUpdate.model_validate(fields)


def test_filters_are_bounded() -> None:
    assert PageFilters().page_size == 20
    for fields in (
        {"page_size": 101},
        {"page": 0},
        {"sort_by": "unknown"},
        {"min_price": "5.00", "max_price": "2.00"},
    ):
        with pytest.raises(ValidationError):
            ProductFilters.model_validate(fields)
