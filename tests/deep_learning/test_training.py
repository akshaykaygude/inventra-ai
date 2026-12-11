"""Real optimization with validation-only checkpoint selection."""

from datetime import date, timedelta
from time import monotonic

import numpy as np
import pandas as pd
import pytest

from inventra_ai.deep_learning.config import DLConfig
from inventra_ai.deep_learning.evaluation.cohorts import cohorts
from inventra_ai.deep_learning.training.engine import fit, output
from inventra_ai.ml.contracts.datasets import CONTRACTS
from inventra_ai.ml.datasets.load import Dataset, Unavailable


def test_exploratory_dates_cannot_be_declared_fresh():
    contract = CONTRACTS["supplier-delay"]
    first = date(2025, 1, 1)
    days = [first + timedelta(days=i) for i in range(12)]
    rows = pd.DataFrame(
        {key: 1.0 for key in contract.required_history}, index=range(12)
    )
    rows[contract.target] = 2
    rows[contract.target_end] = days
    rows[contract.day] = days
    rows["target_censored"] = False
    rows["split"] = ["train"] * 8 + ["validation"] * 2 + ["test"] * 2
    data = Dataset({}, contract, rows)
    config = DLConfig(min_samples=4, previously_observed_through=days[9])
    assert [len(part) for part in cohorts(data, "supplier-delay", config)[0]] == [
        8,
        2,
        2,
    ]
    with pytest.raises(Unavailable, match="overlap"):
        cohorts(
            data,
            "supplier-delay",
            config.model_copy(update={"previously_observed_through": days[10]}),
        )


def test_early_stopping_and_best_epoch():
    contract = CONTRACTS["supplier-delay"]
    rows = pd.DataFrame(
        {field: np.arange(24, dtype=float) for field in contract.numeric}
    )
    rows["unit_of_measure"] = "each"
    rows[contract.target] = 3
    dataset = Dataset({"source_type": "SYNTHETIC"}, contract, rows)
    cfg = DLConfig(hidden_size=8, epochs=5, patience=1, min_samples=10)
    checkpoints = []

    def cost(values):
        checkpoints.append(values.copy())
        return float(len(checkpoints))

    model, _, report = fit(
        dataset,
        "supplier-delay",
        "supplier-ann",
        rows.iloc[:16],
        rows.iloc[16:],
        {},
        cfg,
        monotonic() + 20,
        cost,
    )
    assert report["best_epoch"] == 1
    assert len(report["epochs"]) == 2
    assert np.isfinite(report["epochs"][0]["train_loss"])
    assert model.training is False
    assert output(model, np.zeros((1, report["shape"][0]), dtype=np.float32)).shape == (
        1,
    )
    with pytest.raises(Unavailable, match="time budget"):
        fit(
            dataset,
            "supplier-delay",
            "supplier-ann",
            rows.iloc[:16],
            rows.iloc[16:],
            {},
            cfg,
            monotonic() - 1,
            cost,
        )
