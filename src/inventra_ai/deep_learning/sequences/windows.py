"""Point-in-time sequences over the DEV-018 observed-demand calendar."""

from datetime import timedelta

import numpy as np

from inventra_ai.ml.datasets.load import Unavailable

SCOPE = ["product_id", "warehouse_id", "unit_of_measure"]


def windows(frame, length):
    """Map target row indexes to past-only contiguous observed windows."""
    result = {}
    for _, rows in frame.groupby(SCOPE, sort=False):
        rows = rows.sort_values("date")
        dates = rows.date.to_numpy(dtype="datetime64[D]").astype("int64")
        values = rows.confirmed_demand_quantity.astype(float).to_numpy()
        eligible = rows.demand_observed.eq(True).to_numpy() & np.isfinite(values)
        if len(rows) <= length:
            continue
        valid = np.lib.stride_tricks.sliding_window_view(eligible[:-1], length).all(1)
        contiguous = np.lib.stride_tricks.sliding_window_view(np.diff(dates), length)
        indices = np.flatnonzero(valid & (contiguous == 1).all(1))
        for start in indices:
            result[rows.index[start + length]] = values[start : start + length]
    return result


def serving_window(frame, row, length):
    day = row.date
    mask = frame.date.ge(day - timedelta(days=length)) & frame.date.lt(day)
    for key in SCOPE:
        mask &= frame[key].eq(row[key])
    history = frame.loc[mask].sort_values("date")
    expected = [day - timedelta(days=offset) for offset in range(length, 0, -1)]
    if history.date.tolist() != expected or not history.demand_observed.eq(True).all():
        raise Unavailable("Required contiguous demand sequence is unavailable")
    value = history.confirmed_demand_quantity.astype(float).to_numpy()
    if not np.isfinite(value).all():
        raise Unavailable("Observed demand history is unavailable")
    return value
