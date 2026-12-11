"""Bounded coefficient or SHAP summaries over training-only samples."""

import numpy as np

from inventra_ai.ml.datasets.load import features


def local_explanation(model, contract, rows):
    if not hasattr(model, "named_steps"):
        return {
            "status": "unavailable",
            "reason": "Baseline has no fitted feature effects",
        }
    transformer, estimator = model.steps[0][1], model.steps[1][1]
    if not hasattr(estimator, "coef_"):
        return {
            "status": "unavailable",
            "reason": "Local explanation unavailable for this estimator",
        }
    transformed = transformer.transform(features(rows, contract))[0]
    effects = transformed * np.asarray(estimator.coef_).reshape(-1)
    names = transformer.get_feature_names_out()
    indices = np.argsort(np.abs(effects))[-5:][::-1]
    return {
        "status": "available",
        "method": "linear_contribution_in_transformed_space",
        "features": [
            {"feature": str(names[index]), "contribution": float(effects[index])}
            for index in indices
            if np.isfinite(effects[index])
        ],
    }


def importance(model, contract, train, seed, algorithm):
    if not hasattr(model, "named_steps"):
        return {
            "status": "unavailable",
            "reason": "Baseline has no fitted feature effects",
        }
    preprocessor, estimator = model.steps[0][1], model.steps[1][1]
    names = preprocessor.get_feature_names_out()
    if hasattr(estimator, "coef_"):
        effects = np.abs(estimator.coef_).reshape(-1, len(names)).mean(axis=0)
        method = "mean_absolute_coefficient"
    elif algorithm in {"random-forest", "xgboost", "lightgbm"}:
        try:
            import shap

            sample = features(
                train.sample(min(len(train), 64), random_state=seed), contract
            )
            transformed = preprocessor.transform(sample)
            values = shap.TreeExplainer(estimator)(transformed).values
            effects = np.abs(values).mean(axis=0).reshape(len(names), -1).mean(axis=1)
            method = "mean_absolute_shap"
        except (ImportError, ValueError, TypeError, AttributeError):
            return {
                "status": "unavailable",
                "reason": "Compatible SHAP explainer unavailable",
            }
    else:
        return {
            "status": "unavailable",
            "reason": "Estimator has no supported explanation",
        }
    return {
        "status": "available",
        "method": method,
        "features": [
            {"feature": str(names[index]), "importance": float(effects[index])}
            for index in np.argsort(effects)[-15:][::-1]
            if np.isfinite(effects[index])
        ],
    }
