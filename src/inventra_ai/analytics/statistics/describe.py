"""Finite descriptive statistics with explicit sample boundaries."""

from collections import Counter
from math import isfinite

import numpy as np
from scipy.stats import pearsonr, spearmanr


def finite(values):
    result = []
    for value in values:
        try:
            numeric = float(value)
        except (ValueError, TypeError, OverflowError):
            continue
        if isfinite(numeric):
            result.append(numeric)
    return np.array(result)


def describe(values, minimum):
    sample = finite(values)
    n = len(sample)
    if not n:
        return {"count": 0, "sufficient_sample": False}
    result = {
        "count": n,
        "minimum": float(sample.min()),
        "maximum": float(sample.max()),
        "sufficient_sample": n >= minimum,
    }
    if n < minimum:
        return result
    low, median, high, p95 = (float(v) for v in np.percentile(sample, [25, 50, 75, 95]))
    spread = high - low
    average = float(sample.mean())
    modes = Counter(sample.tolist()).most_common(2)
    return result | {
        "mean": average,
        "median": median,
        "mode": modes[0][0]
        if modes[0][1] > 1 and (len(modes) == 1 or modes[0][1] > modes[1][1])
        else None,
        "variance": float(sample.var()),
        "standard_deviation": float(sample.std()),
        "percentiles": {"p25": low, "p50": median, "p75": high, "p95": p95},
        "interquartile_range": spread,
        "coefficient_of_variation": float(sample.std()) / average
        if average > 0
        else None,
        "outlier_count": int(
            ((sample < low - 1.5 * spread) | (sample > high + 1.5 * spread)).sum()
        ),
    }


def correlation(left, right, minimum):
    pairs = []
    for x, y in zip(left, right, strict=True):
        nums = finite((x, y))
        if len(nums) == 2:
            pairs.append(nums)
    result = {"count": len(pairs), "pearson": None, "spearman": None}
    if len(pairs) < minimum:
        return result
    x, y = np.asarray(pairs).T
    if np.ptp(x) == 0 or np.ptp(y) == 0:
        return result
    return result | {
        "pearson": float(pearsonr(x, y).statistic),
        "spearman": float(spearmanr(x, y).statistic),
    }
