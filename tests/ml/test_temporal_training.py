"""Point-in-time, preprocessing, and metric checks for DEV-020."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LinearRegression

from inventra_ai.ml.config import MLConfig
from inventra_ai.ml.contracts.datasets import CONTRACTS
from inventra_ai.ml.datasets.load import (
    Dataset,
    Unavailable,
    eligible,
    features,
    validate_contract,
)
from inventra_ai.ml.evaluation.metrics import evaluate
from inventra_ai.ml.inference.service import next_demand_row
from inventra_ai.ml.monitoring.service import numerical_drift
from inventra_ai.ml.preprocessing.pipeline import pipeline
from inventra_ai.ml.splitting.temporal import expanding_folds
from inventra_ai.ml.training.run import train_models


def test_preprocessing_fit_uses_only_prior_rows_and_ignores_unknown_category():
    contract = CONTRACTS["demand"]
    rows = pd.DataFrame({field: [1.0, np.nan, 999.0] for field in contract.numeric})
    rows["unit_of_measure"] = ["each", "each", "box"]
    rows[contract.target] = [1, 2, 999]
    prepared = features(rows, contract)
    model = pipeline(contract, LinearRegression()).fit(prepared.iloc[:2], [1, 2])
    transformer = model.named_steps["features"]
    assert transformer.named_transformers_["numeric"]["impute"].statistics_[0] == 1
    assert transformer.transform(prepared.iloc[2:])[0, -1] == 0
    assert contract.target not in prepared
    assert list(prepared) == [*contract.numeric, *contract.categorical]


def test_global_windows_purge_outcomes_at_validation_start():
    contract = CONTRACTS["supplier-delay"]
    start = date(2025, 1, 1)
    rows = pd.DataFrame(
        {
            contract.day: [start + timedelta(days=i // 2) for i in range(24)],
            "target_end": [start + timedelta(days=i // 2 + 2) for i in range(24)],
        }
    )
    windows = list(expanding_folds(rows, contract, 2, 2))
    assert len(windows) == 2
    for train, validation in windows:
        assert (
            rows.iloc[train].target_end.max()
            < rows.iloc[validation][contract.day].min()
        )


def test_extended_demand_row_uses_last_observation_and_never_future_target():
    end = date(2025, 1, 10)
    rows = pd.DataFrame(
        {
            "date": [end - timedelta(days=i) for i in range(9, -1, -1)],
            "unit_of_measure": "each",
            "product_id": "p",
            "warehouse_id": "w",
            "confirmed_demand_quantity": np.arange(1, 11, dtype=float),
        }
    )
    (record,) = next_demand_row(rows, end + timedelta(days=1)).to_dict("records")
    assert record["demand_lag_1"] == 10
    assert record["demand_lag_7"] == 4
    assert record["rolling_mean_7"] == 7
    assert pd.isna(record["confirmed_demand_quantity"])
    assert next_demand_row(rows, end + timedelta(days=2)).empty


def test_censoring_and_single_class_fail_safely():
    contract = CONTRACTS["expiry-risk"]
    rows = pd.DataFrame({field: [1.0] * 9 for field in contract.numeric})
    rows[contract.target] = True
    rows["target_censored"] = [False] * 8 + [True]
    rows[contract.target_end] = date(2025, 1, 30)
    rows["split"] = ["train"] * 5 + ["validation"] * 2 + ["test"] * 2
    assert len(eligible(rows, contract, supervised=True)) == 8
    dataset = Dataset({"source_type": "SYNTHETIC"}, contract, rows)
    with pytest.raises(Unavailable, match="target diversity"):
        train_models(dataset, "expiry-risk", MLConfig(min_train_rows=3))


def test_manifest_source_and_target_validation():
    contract = CONTRACTS["demand"]
    rows = pd.DataFrame({field: [1] for field in contract.numeric})
    rows["unit_of_measure"] = "each"
    rows["product_id"] = "p"
    rows["warehouse_id"] = "w"
    rows["source_type"] = "OPERATIONAL"
    rows["date"] = date(2025, 1, 1)
    rows["split"] = "train"
    rows[contract.target] = 1
    manifest = {
        "feature_columns": [*contract.numeric, *contract.categorical],
        "target_columns": [contract.target],
        "split_counts": {"train": 1},
        "date_range": ["2025-01-01", "2025-01-01"],
        "split_boundaries": {"test_start": None},
    }
    validate_contract(rows, manifest, contract, "OPERATIONAL")
    with pytest.raises(ValueError, match="Mixed"):
        validate_contract(rows, manifest, contract, "SYNTHETIC")
    with pytest.raises(ValueError, match="Required columns"):
        validate_contract(
            rows.drop(columns=contract.target), manifest, contract, "OPERATIONAL"
        )


def test_undefined_metrics_and_drift_are_explicit():
    assert evaluate("demand", pd.Series([0, 0]), [2, 5], 0.5)["wape"] is None
    assert (
        evaluate("expiry-risk", pd.Series([1, 1]), [0.9, 0.8], 0.5)["roc_auc"] is None
    )
    report = evaluate(
        "anomaly", pd.Series([None, None]), [0.2, 0.9], 0.5, verified_labels=False
    )
    assert report["flagged"] == 1 and "precision" not in report
    config = MLConfig(min_drift_rows=10)
    assert numerical_drift([0], [0], config)["status"] == "insufficient_sample"
    assert numerical_drift(range(20), range(20), config)["drift"] is False
    assert numerical_drift(range(20), range(20, 40), config)["drift"] is True
