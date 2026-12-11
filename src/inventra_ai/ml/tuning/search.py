"""Bounded Optuna search spaces for eligible candidates."""


def parameters(trial, name):
    match name:
        case "logistic":
            return {"C": trial.suggest_float("C", 0.01, 10, log=True)}
        case "random-forest" | "xgboost" | "lightgbm":
            return {
                "max_depth": trial.suggest_int("max_depth", 2, 8),
                "n_estimators": trial.suggest_int("n_estimators", 30, 150),
            }
        case "local-outlier-factor":
            return {"n_neighbors": trial.suggest_int("n_neighbors", 5, 30)}
        case "isolation-forest":
            return {"n_estimators": trial.suggest_int("n_estimators", 30, 150)}
        case _:
            return {}
