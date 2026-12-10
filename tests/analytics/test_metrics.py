"""Deterministic acceptance examples for BI metric arithmetic."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID

from inventra_ai.analytics.config import AnalyticsConfig
from inventra_ai.analytics.metrics import growth, ratio
from inventra_ai.analytics.reports.export import safe_cell
from inventra_ai.analytics.segmentation.classify import (
    classify_abc,
    classify_xyz,
    inactivity,
)
from inventra_ai.analytics.services.business import (
    expiry,
    expiry_totals,
    period,
    sales,
    stock_totals,
)
from inventra_ai.analytics.statistics.describe import correlation, describe


def test_confirmed_demand_and_posted_value_have_independent_clocks():
    day = date(2025, 1, 9)
    repo = SimpleNamespace(
        filters=SimpleNamespace(grain="day"),
        values=lambda *_args, **_kwargs: [
            {
                "currency": "INR",
                "unit_of_measure": "each",
                "quantity": Decimal("80"),
                "value": Decimal("4000.00"),
                "lines": 1,
            }
        ],
        cohorts=lambda *_args: [
            {
                "status": "PARTIALLY_FULFILLED",
                "confirmed_on": day,
                "currency": "INR",
                "unit_of_measure": "each",
                "ordered_quantity": Decimal("100"),
                "posted_quantity": Decimal("80"),
            }
        ],
    )
    (result,) = sales(repo)
    assert result["order_fulfillment_rate"] == Decimal(".80")
    assert result["gross_fulfilled_sales_value"] == Decimal("4000.00")
    assert period(day, "week") == date(2025, 1, 6)
    assert period(day, "month") == date(2025, 1, 1)
    assert ratio(Decimal("2"), 0) is None
    assert growth(Decimal("5"), Decimal("4")) == Decimal(".25")


def test_currency_ties_and_zero_mean():
    config = AnalyticsConfig(min_samples=3)
    items = [
        {
            "product_id": UUID(int=i),
            "currency": currency,
            "value": Decimal(value) if value is not None else None,
        }
        for i, (currency, value) in enumerate(
            [
                ("INR", "80"),
                ("INR", "10"),
                ("INR", "10"),
                ("INR", "0"),
                ("USD", "1"),
                ("INR", None),
            ],
            1,
        )
    ]
    cls = {r["product_id"].int: r for r in classify_abc(items, config)}
    assert [cls[i]["abc_class"] for i in range(1, 7)] == ["A", "B", "B", "C", "A", None]
    assert cls[2]["rank"] == cls[3]["rank"] == 2
    assert classify_xyz([5, 5, 5, None], config)["xyz_class"] == "X"
    assert classify_xyz([0, 0, 0], config)["xyz_reason"] == "zero_mean"
    assert classify_xyz([None, 2], config)["xyz_reason"] == "insufficient_history"


def test_known_eligibility_numeric_statistics_and_export_safety():
    fields = {"unit_of_measure": "each", "quantity_on_hand": Decimal("4")}
    (result,) = stock_totals(
        [fields | {"eligible_quantity": 2}, fields | {"eligible_quantity": None}],
        ("unit_of_measure",),
    )
    assert result["quantity_on_hand"] == 8
    assert result["eligible_quantity"] is None
    assert describe([1, 2, 3, 4, 100, None], 3)["outlier_count"] == 1
    assert describe([4, 4, 4], 3)["standard_deviation"] == 0
    assert correlation([1, 2, 3], [2, 4, 6], 3)["spearman"] == 1
    assert correlation([1, 1, 1], [2, 4, 6], 3)["pearson"] is None
    assert safe_cell("  =1+1") == "'  =1+1"
    assert safe_cell("\tcommand") == "'\tcommand"
    assert safe_cell("INR") == "INR"


def test_inactivity_requires_contiguous_observed_zero_days():
    day = date(2025, 4, 1)
    scope = {
        "product_id": UUID(int=1),
        "warehouse_id": UUID(int=2),
        "unit_of_measure": "each",
    }
    physical = scope | {
        "quantity_on_hand": Decimal(10),
        "eligible_quantity": Decimal(5),
    }
    daily = [
        scope
        | {
            "date": day - timedelta(days=i),
            "demand_observed": True,
            "confirmed_demand_quantity": Decimal(0),
        }
        for i in range(90)
    ]
    repo = SimpleNamespace(
        snapshot=lambda *_args: ([physical], day),
        facts=lambda *_args: daily,
        products=lambda: [
            {
                "id": scope["product_id"],
                "name": "Fixture",
                "created_at": datetime(2024, 1, 1, tzinfo=UTC),
            }
        ],
        config=AnalyticsConfig(),
        zone=UTC,
    )
    assert inactivity(repo)[0]["classification"] == "dead_stock_candidate"
    daily[40]["demand_observed"] = False
    assert inactivity(repo)[0]["classification"] == "slow_moving"
    daily[20]["demand_observed"] = False
    assert inactivity(repo)[0]["classification"] == "insufficient_history"
    physical["eligible_quantity"] = Decimal(0)
    assert inactivity(repo)[0]["classification"] == "blocked_or_expired"


def test_expiry_calendar_keeps_today_and_preserves_unknown_cost():
    day = date(2025, 2, 1)
    common = {
        "product_id": UUID(int=1),
        "warehouse_id": UUID(int=2),
        "unit_of_measure": "each",
        "quantity_on_hand": Decimal(3),
        "manufacturing_date": day - timedelta(days=10),
    }
    rows = [
        common
        | {
            "batch_id": UUID(int=i),
            "expiry_date": day + timedelta(days=i - 2),
            "expiry_classification": code,
        }
        for i, code in [(1, "EXPIRED"), (2, "CRITICAL"), (3, "NEAR_EXPIRY")]
    ]
    repo = SimpleNamespace(snapshot=lambda *_args: (rows, day), facts=lambda *_args: [])
    calendar, _ = expiry(repo, calendar=True)
    assert [row["days_until_expiry"] for row in calendar] == [0, 1]
    (summary,) = expiry_totals(rows)
    assert summary["expired_quantity"] == summary["critical_quantity"] == 3
    assert summary["estimated_expiry_cost"] is None
