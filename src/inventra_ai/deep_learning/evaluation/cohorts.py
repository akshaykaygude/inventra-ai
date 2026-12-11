"""Matched evaluation cohorts for classical and neural candidates."""

from inventra_ai.deep_learning.sequences.windows import windows
from inventra_ai.ml.datasets.load import Unavailable, eligible


def cohorts(dataset, family, config):
    rows = eligible(dataset.frame, dataset.contract, supervised=family != "anomaly")
    history = (
        windows(dataset.frame, config.sequence_length) if family == "demand" else {}
    )
    if family == "demand":
        rows = rows.loc[rows.index.isin(history)]
    parts = tuple(
        rows.loc[rows.split.eq(key)] for key in ("train", "validation", "test")
    )
    if len(parts[0]) < config.min_samples or any(part.empty for part in parts[1:]):
        raise Unavailable(
            "Insufficient eligible observations across chronological partitions"
        )
    if config.previously_observed_through and (
        parts[2][dataset.contract.day].min() <= config.previously_observed_through
    ):
        raise Unavailable("Frozen test dates overlap the declared observation cutoff")
    return parts, history
