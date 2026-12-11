"""Allowlisted DEV-018 model inputs and targets."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DatasetContract:
    name: str
    day: str
    target: str
    numeric: tuple[str, ...]
    categorical: tuple[str, ...]
    required_history: tuple[str, ...]
    subject: tuple[str, ...]
    target_end: str | None = None


SCOPE = ("product_id", "warehouse_id")
UNIT = ("unit_of_measure",)
CONTRACTS = {
    "demand": DatasetContract(
        "demand_forecasting",
        "date",
        "confirmed_demand_quantity",
        (
            "demand_lag_1",
            "demand_lag_7",
            "demand_lag_14",
            "demand_lag_28",
            "rolling_mean_7",
            "rolling_mean_14",
            "rolling_mean_30",
            "rolling_std_7",
            "rolling_std_30",
            "rolling_min_7",
            "rolling_max_7",
            "day_of_week",
            "month",
            "weekend_indicator",
        ),
        UNIT,
        ("demand_lag_1", "demand_lag_7", "rolling_mean_7"),
        SCOPE,
    ),
    "expiry-risk": DatasetContract(
        "expiry_risk",
        "snapshot_date",
        "future_expiry_exposure",
        (
            "days_until_expiry",
            "batch_age_days",
            "remaining_shelf_life_ratio",
            "quantity_on_hand",
            "eligible_quantity",
            "historical_sales_velocity",
            "historical_stockout_frequency",
            "estimated_days_to_clear",
            "daily_turnover_proxy",
            "historical_expiry_exposure",
        ),
        UNIT,
        ("days_until_expiry", "quantity_on_hand"),
        (*SCOPE, "batch_id"),
        "target_end",
    ),
    "supplier-delay": DatasetContract(
        "supplier_performance",
        "confirmed_on",
        "delivery_delay_days",
        (
            "ordered_quantity",
            "expected_lead_time_days",
            "historical_fill_rate",
            "historical_average_lead_time",
            "historical_delay_frequency",
        ),
        UNIT,
        ("expected_lead_time_days", "historical_delay_frequency"),
        ("supplier_id", "product_id", "purchase_order_item_id"),
        "target_end",
    ),
    "anomaly": DatasetContract(
        "inventory_anomaly",
        "date",
        "anomaly_label",
        (
            "movement_quantity",
            "historical_average_movement",
            "historical_movement_std",
            "movement_frequency",
            "adjustment_frequency",
            "hour_of_day",
            "day_of_week",
        ),
        (*UNIT, "transaction_type"),
        ("historical_average_movement",),
        ("id",),
    ),
}
