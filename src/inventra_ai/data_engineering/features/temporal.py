"""Prior-only temporal features and chronological split assignment."""

from datetime import timedelta

import numpy as np
import pandas as pd


def safe_ratio(numerator, denominator):
    return numerator.astype(float).div(denominator.astype(float).replace(0, np.nan))


def calendar(frame, day):
    dates = pd.to_datetime(frame[day])
    frame["day_of_week"] = dates.dt.dayofweek
    frame["month"] = dates.dt.month
    frame["weekend_indicator"] = frame.day_of_week.ge(5)
    return frame


def daily_windows(frame, keys, value):
    sorted_frame = frame.sort_values([*keys, "date"]).copy()
    groups = (
        sorted_frame[value].astype(float).groupby([sorted_frame[key] for key in keys])
    )
    for lag in (1, 7, 14, 28):
        sorted_frame[f"demand_lag_{lag}"] = groups.shift(lag)
    for size in (7, 14, 30):
        sorted_frame[f"rolling_mean_{size}"] = groups.transform(
            lambda series: series.shift().rolling(size, min_periods=size).mean()
        )
    for size in (7, 30):
        sorted_frame[f"rolling_std_{size}"] = groups.transform(
            lambda series: series.shift().rolling(size, min_periods=size).std(ddof=0)
        )
    for name in ("min", "max"):
        sorted_frame[f"rolling_{name}_7"] = groups.transform(
            lambda series: getattr(series.shift().rolling(7, min_periods=7), name)()
        )
    return sorted_frame


def prior_daily_mean(frame, keys, value, window=30):
    return (
        frame[value]
        .astype(float)
        .groupby([frame[key] for key in keys])
        .transform(lambda series: series.shift().rolling(window, min_periods=1).mean())
    )


def chronology(
    frame, date_column, train_fraction, validation_fraction, target_end=None
):
    days = sorted(set(frame[date_column].dropna()))
    size = len(days)
    first = second = None
    if size >= 3:
        train = max(1, min(int(size * train_fraction), size - 2))
        validation = int(size * (train_fraction + validation_fraction))
        first = days[train]
        second = days[max(train + 1, min(validation, size - 1))]
    frame = frame.copy()
    frame["split"] = "train"
    if second is not None:
        frame.loc[frame[date_column].ge(first), "split"] = "validation"
        frame.loc[frame[date_column].ge(second), "split"] = "test"
        if target_end is not None:
            target = frame[target_end]
            for name, boundary in (("train", first), ("validation", second)):
                overlap = target.map(lambda day: pd.notna(day) and day >= boundary)
                frame.loc[frame.split.eq(name) & overlap, "split"] = "purged"
    return frame, {
        "validation_start": first.isoformat() if first else None,
        "test_start": second.isoformat() if second else None,
        "method": "global_observation_dates",
        "purged_rows": int(frame.split.eq("purged").sum()),
    }


def next_day(series):
    return series.map(lambda day: day + timedelta(days=1) if pd.notna(day) else None)
