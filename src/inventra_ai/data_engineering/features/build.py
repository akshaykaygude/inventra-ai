"""Dataset projections with explicit feature, diagnostic and target fields."""

import numpy as np
import pandas as pd

from inventra_ai.data_engineering.extractors.postgresql import RowLimitExceeded
from inventra_ai.data_engineering.features.temporal import (
    calendar,
    daily_windows,
    next_day,
    prior_daily_mean,
    safe_ratio,
)

SCOPE = ["product_id", "warehouse_id", "unit_of_measure"]


def _dense(frame, max_rows):
    blocks = []
    count = 0
    for keys, group in frame.groupby(SCOPE, sort=True):
        start, end = group.date.min(), group.date.max()
        count += (end - start).days + 1
        if count > max_rows:
            raise RowLimitExceeded("Feature calendar exceeded configured row limit")
        columns = [field for field in group if field not in [*SCOPE, "date"]]
        dates = pd.date_range(start, end).date
        block = (
            group.set_index("date")[columns]
            .reindex(dates)
            .rename_axis("date")
            .reset_index()
        )
        for key, value in zip(SCOPE, keys, strict=True):
            block[key] = value
        blocks.append(block)
    return pd.concat(blocks, ignore_index=True) if blocks else frame.copy()


def demand(data, max_rows):
    tables = data.tables
    frame = _dense(tables["fact_daily_demand"], max_rows)
    frame["demand_observed"] = frame.demand_observed.eq(True)
    frame = daily_windows(frame, SCOPE, "confirmed_demand_quantity")
    inventory = tables["fact_inventory_daily_snapshot"]
    past = inventory[["date", *SCOPE, "quantity_on_hand"]].copy()
    past["date"] = next_day(past.date)
    past = past.rename(columns={"quantity_on_hand": "historical_inventory_quantity"})
    frame = frame.merge(past, on=["date", *SCOPE], how="left", validate="one_to_one")
    frame["stockout_indicator"] = frame.historical_inventory_quantity.eq(0).where(
        frame.historical_inventory_quantity.notna()
    )
    product = tables["dim_product"][["id", "category_id", "updated_at"]].rename(
        columns={"id": "product_id"},
    )
    frame = frame.merge(product, on="product_id", how="left", validate="many_to_one")
    first_instant = pd.to_datetime(frame.date, utc=True)
    # Updated dimensions are used only when known before the target date.
    frame["category_id"] = frame.category_id.where(
        pd.to_datetime(frame.updated_at, utc=True)
        < first_instant - pd.Timedelta(days=1)
    )
    frame = calendar(frame.drop(columns="updated_at"), "date")
    excluded = {"confirmed_demand_quantity", "fulfilled_quantity", "demand_observed"}
    return frame, "date", excluded, ["confirmed_demand_quantity"], None


def expiry(data, max_rows):
    snapshots = data.tables["fact_batch_expiry_snapshot"].copy()
    snapshots = snapshots.rename(columns={"date": "snapshot_date"})
    snapshots = snapshots.drop(
        columns=["expiry_classification", "lifecycle_status", "history_kind"]
    )
    expiry_day = pd.to_datetime(snapshots.expiry_date)
    snapshot_day = pd.to_datetime(snapshots.snapshot_date)
    manufactured = pd.to_datetime(snapshots.manufacturing_date)
    snapshots["days_until_expiry"] = (expiry_day - snapshot_day).dt.days
    snapshots["batch_age_days"] = (snapshot_day - manufactured).dt.days
    snapshots["remaining_shelf_life_ratio"] = safe_ratio(
        snapshots.days_until_expiry,
        (expiry_day - manufactured).dt.days,
    )
    demand_frame = _dense(data.tables["fact_daily_demand"], max_rows).sort_values(
        [*SCOPE, "date"]
    )
    demand_frame["historical_sales_velocity"] = prior_daily_mean(
        demand_frame, SCOPE, "fulfilled_quantity"
    )
    history = (
        data.tables["fact_inventory_daily_snapshot"]
        .sort_values([*SCOPE, "date"])
        .copy()
    )
    history["stockout"] = history.quantity_on_hand.eq(0).astype(int)
    history["historical_stockout_frequency"] = prior_daily_mean(
        history, SCOPE, "stockout"
    )
    dates = ["snapshot_date", *SCOPE]
    for source, feature in (
        (demand_frame, "historical_sales_velocity"),
        (history, "historical_stockout_frequency"),
    ):
        snapshots = snapshots.merge(
            source[["date", *SCOPE, feature]].rename(columns={"date": "snapshot_date"}),
            on=dates,
            how="left",
            validate="many_to_one",
        )
    quantity = snapshots.eligible_quantity.where(snapshots.eligible_quantity.notna())
    snapshots["estimated_days_to_clear"] = safe_ratio(
        quantity, snapshots.historical_sales_velocity
    )
    snapshots["daily_turnover_proxy"] = safe_ratio(
        snapshots.historical_sales_velocity, snapshots.quantity_on_hand
    )
    exposure = (
        data.tables["fact_batch_expiry_snapshot"]
        .sort_values([*SCOPE, "batch_id", "date"])
        .copy()
    )
    exposure["expired"] = (
        exposure.expiry_classification.eq("EXPIRED")
        .where(exposure.expiry_classification.notna())
        .astype(float)
    )
    exposure["historical_expiry_exposure"] = prior_daily_mean(
        exposure, [*SCOPE, "batch_id"], "expired"
    )
    snapshots = snapshots.merge(
        exposure[["date", *SCOPE, "batch_id", "historical_expiry_exposure"]].rename(
            columns={"date": "snapshot_date"}
        ),
        on=[*dates, "batch_id"],
        how="left",
        validate="one_to_one",
    )
    snapshots["target_end"] = next_day(snapshots.expiry_date)
    outcome = snapshots[
        ["snapshot_date", *SCOPE, "batch_id", "quantity_on_hand"]
    ].rename(
        columns={"snapshot_date": "target_end", "quantity_on_hand": "future_quantity"},
    )
    # Pandas merges null keys as equal, so only actual dated target rows can match.
    snapshots = snapshots.merge(
        outcome,
        on=["target_end", *SCOPE, "batch_id"],
        how="left",
        validate="many_to_one",
    )
    known = snapshots.future_quantity.notna() & snapshots.days_until_expiry.ge(0)
    snapshots["target_censored"] = ~known
    snapshots["future_expiry_exposure"] = snapshots.future_quantity.gt(0).where(known)
    snapshots = snapshots.drop(columns="future_quantity")
    return (
        snapshots,
        "snapshot_date",
        {"target_end", "target_censored"},
        ["future_expiry_exposure"],
        "target_end",
    )


def supplier(data, _max_rows):
    frame = data.purchases[data.purchases.confirmed_on.notna()].copy()
    full = (
        frame.received_quantity.eq(frame.ordered_quantity)
        & frame.completion_date.notna()
    )
    frame["target_end"] = frame.completion_date.where(full)
    frame["historical_available_on"] = frame.target_end.combine_first(frame.closed_on)
    frame["target_censored"] = ~full
    frame["actual_lead_time_days"] = frame.actual_lead_time_days.where(full)
    frame["delivery_delay_days"] = [
        (completed - expected).days
        if pd.notna(completed) and pd.notna(expected)
        else None
        for completed, expected in zip(
            frame.target_end, frame.expected_delivery_date, strict=True
        )
    ]
    frame["on_time_delivery_indicator"] = frame.delivery_delay_days.le(0).where(
        frame.delivery_delay_days.notna()
    )
    frame["expected_lead_time_days"] = [
        (expected - confirmed).days if pd.notna(expected) else None
        for expected, confirmed in zip(
            frame.expected_delivery_date, frame.confirmed_on, strict=True
        )
    ]
    feature_cols = [
        "historical_fill_rate",
        "historical_average_lead_time",
        "historical_delay_frequency",
    ]
    histories = []
    for _, group in frame.groupby(
        ["supplier_id", "product_id", "unit_of_measure"], sort=False
    ):
        group = group.copy()
        historical = group[group.historical_available_on.notna()].sort_values(
            "historical_available_on"
        )
        days = pd.to_datetime(historical.historical_available_on).to_numpy(
            dtype="datetime64[ns]"
        )
        prior = days.searchsorted(
            pd.to_datetime(group.confirmed_on).to_numpy(), side="left"
        )
        valid_delay = historical.delivery_delay_days.notna().to_numpy()
        sums = (
            historical.received_quantity.astype(float).to_numpy(),
            historical.ordered_quantity.astype(float).to_numpy(),
            historical.actual_lead_time_days.astype(float).fillna(0).to_numpy(),
            historical.actual_lead_time_days.notna().to_numpy(),
            historical.delivery_delay_days.gt(0).to_numpy(),
            valid_delay,
        )
        received, ordered, lead, lead_count, delayed, eligible = (
            np.append(0, np.cumsum(values))[prior] for values in sums
        )
        for key, numerator, denominator in zip(
            feature_cols,
            (received, lead, delayed),
            (ordered, lead_count, eligible),
            strict=True,
        ):
            group[key] = np.divide(
                numerator,
                denominator,
                out=np.full(len(group), np.nan),
                where=denominator != 0,
            )
        histories.append(group)
    frame = (
        pd.concat(histories, ignore_index=True)
        if histories
        else frame.assign(**dict.fromkeys(feature_cols, np.nan))
    )
    frame = frame.drop(
        columns=["status", "completion_date", "historical_available_on", "closed_on"]
    )
    targets = [
        "actual_lead_time_days",
        "delivery_delay_days",
        "on_time_delivery_indicator",
    ]
    return (
        frame,
        "confirmed_on",
        {"received_quantity", "target_end", "target_censored"},
        targets,
        "target_end",
    )


def anomaly(data, _max_rows):
    frame = (
        data.tables["fact_stock_movements"]
        .rename(
            columns={"quantity": "movement_quantity"},
        )
        .copy()
    )
    frame["movement_timestamp"] = pd.to_datetime(frame.movement_timestamp, utc=True)
    frame["adjustment"] = frame.transaction_type.str.startswith("ADJUSTMENT")
    group = [*SCOPE, "movement_timestamp"]
    stats = (
        frame.assign(
            amount=frame.movement_quantity.astype(float),
            squared=frame.movement_quantity.astype(float).pow(2),
        )
        .groupby(group, as_index=False)
        .agg(
            count=("amount", "size"),
            total=("amount", "sum"),
            squares=("squared", "sum"),
            adjustments=("adjustment", "sum"),
        )
        .sort_values(group)
    )
    for field in ("count", "total", "squares", "adjustments"):
        stats[field] = stats.groupby(SCOPE)[field].cumsum() - stats[field]
    stats["historical_average_movement"] = safe_ratio(stats.total, stats["count"])
    variance = safe_ratio(
        stats.squares, stats["count"]
    ) - stats.historical_average_movement.pow(2)
    stats["historical_movement_std"] = variance.clip(lower=0).pow(0.5)
    stats["movement_frequency"] = stats["count"]
    stats["adjustment_frequency"] = safe_ratio(stats.adjustments, stats["count"])
    frame = frame.merge(
        stats[
            group
            + [
                "historical_average_movement",
                "historical_movement_std",
                "movement_frequency",
                "adjustment_frequency",
            ]
        ],
        on=group,
        how="left",
        validate="many_to_one",
    )
    frame["hour_of_day"] = pd.to_datetime(frame.movement_timestamp, utc=True).dt.hour
    frame = calendar(frame.drop(columns="adjustment"), "date")
    return frame, "date", set(), ["anomaly_label"], None


BUILDERS = {
    "demand_forecasting": demand,
    "expiry_risk": expiry,
    "supplier_performance": supplier,
    "inventory_anomaly": anomaly,
}
