"""Candidate estimators with explicit CPU and seed controls."""

from sklearn.ensemble import (
    IsolationForest,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.neighbors import LocalOutlierFactor

from inventra_ai.ml.preprocessing.pipeline import pipeline

ALGORITHMS = {
    "demand": ("linear", "random-forest", "xgboost", "lightgbm"),
    "expiry-risk": ("logistic", "random-forest", "xgboost", "lightgbm"),
    "supplier-delay": ("linear", "random-forest", "xgboost"),
    "anomaly": ("isolation-forest", "local-outlier-factor"),
}


def candidate(name, family, contract, config, params, n_rows, y):
    classification = family == "expiry-risk"
    jobs = {"n_jobs": config.threads}
    seeded = jobs | {"random_state": config.seed}
    if name == "linear":
        estimator = LinearRegression(**jobs)
    elif name == "logistic":
        estimator = LogisticRegression(max_iter=500, class_weight="balanced", **params)
    elif name == "random-forest":
        cls = RandomForestClassifier if classification else RandomForestRegressor
        weights = {"class_weight": "balanced"} if classification else {}
        estimator = cls(**({"n_estimators": 100} | seeded | weights | params))
    elif name == "xgboost":
        from xgboost import XGBClassifier, XGBRegressor

        cls = XGBClassifier if classification else XGBRegressor
        weights = (
            {"scale_pos_weight": float((y == 0).sum() / (y == 1).sum())}
            if (classification)
            else {}
        )
        estimator = cls(**({"n_estimators": 100} | seeded | weights | params))
    elif name == "lightgbm":
        from lightgbm import LGBMClassifier, LGBMRegressor

        cls = LGBMClassifier if classification else LGBMRegressor
        weights = {"class_weight": "balanced"} if classification else {}
        estimator = cls(
            **({"verbosity": -1, "n_estimators": 100} | seeded | weights | params)
        )
    elif name == "isolation-forest":
        estimator = IsolationForest(**({"n_estimators": 100} | seeded | params))
    else:
        neighbors = min(params.get("n_neighbors", 20), n_rows - 1)
        estimator = LocalOutlierFactor(novelty=True, n_neighbors=neighbors, **jobs)
    return pipeline(
        contract, estimator, scale=name in {"logistic", "local-outlier-factor"}
    )
