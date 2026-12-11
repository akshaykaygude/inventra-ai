"""Compare models on temporal validation and score the winner once on test."""

from time import monotonic

import numpy as np
from sklearn.metrics import f1_score
from threadpoolctl import threadpool_limits

from inventra_ai.ml.baselines.models import ALGORITHMS as BASELINES
from inventra_ai.ml.baselines.models import Baseline
from inventra_ai.ml.datasets.load import Unavailable, eligible, features
from inventra_ai.ml.evaluation.metrics import evaluate
from inventra_ai.ml.models.candidates import ALGORITHMS, candidate
from inventra_ai.ml.splitting.temporal import expanding_folds
from inventra_ai.ml.tuning.search import parameters


def scores(model, contract, family, rows):
    if isinstance(model, Baseline):
        predicted = model.predict(rows)
    else:
        inputs = features(rows, contract)
        if family == "expiry-risk":
            predicted = model.predict_proba(inputs)[:, 1]
        elif family == "anomaly":
            predicted = -model.score_samples(inputs)
        else:
            predicted = model.predict(inputs)
    if not np.isfinite(predicted).all():
        raise ValueError("Model produced non-finite scores")
    return np.maximum(predicted, 0) if family == "demand" else predicted


def metrics(family, contract, rows, predicted, threshold, source):
    result = {
        "dates": [
            rows[contract.day].min().isoformat(),
            rows[contract.day].max().isoformat(),
        ],
        "count": len(rows),
    }
    if family == "demand":
        aligned = rows.assign(_predicted=predicted)
        result["units"] = {
            unit: evaluate(family, group[contract.target], group._predicted, threshold)
            for unit, group in aligned.groupby("unit_of_measure")
        }
        result["segments"] = [
            {
                "product_id": product,
                "warehouse_id": warehouse,
                "unit": unit,
                **evaluate(family, group[contract.target], group._predicted, threshold),
            }
            for (product, warehouse, unit), group in aligned.groupby(
                ["product_id", "warehouse_id", "unit_of_measure"]
            )
            if len(group) >= 7
        ]
    else:
        result.update(
            evaluate(
                family,
                rows[contract.target],
                predicted,
                threshold,
                verified_labels=source == "SYNTHETIC" or family != "anomaly",
            )
        )
    return result


def objective(family, result):
    if family == "demand":
        rates = [
            item["wape"]
            for item in result["units"].values()
            if item["wape"] is not None
        ]
        return float(np.mean(rates)) if rates else None
    if family == "supplier-delay":
        return result["mae"]
    value = result.get("pr_auc")
    return -value if value is not None else None


def fit(name, family, contract, config, train, params):
    y = train[contract.target]
    with threadpool_limits(limits=config.threads):
        if name in BASELINES[family]:
            return Baseline(name).fit(train, y)
        if family == "expiry-risk":
            y = y.astype(int)
        model = candidate(name, family, contract, config, params, len(train), y)
        x = features(train, contract)
        return model.fit(x) if family == "anomaly" else model.fit(x, y.astype(float))


def threshold_for(family, model, contract, config, train, validation, predictions):
    if family == "anomaly":
        reference = scores(model, contract, family, train)
        return float(np.quantile(reference, 1 - config.contamination))
    if family == "expiry-risk" and validation[contract.target].nunique() == 2:
        y = validation[contract.target].astype(int)
        grid = [config.classification_threshold, *np.linspace(0.1, 0.9, 17)]
        return float(
            max(
                grid,
                key=lambda cutoff: f1_score(y, predictions >= cutoff, zero_division=0),
            )
        )
    return config.classification_threshold


def tune(name, family, contract, config, train, source, deadline):
    if not config.trials or name == "linear" or monotonic() >= deadline:
        return {}, []
    import optuna

    folds = list(
        expanding_folds(train, contract, config.cv_folds, config.min_train_rows)
    )
    if family == "expiry-risk":
        folds = [
            (left, right)
            for left, right in folds
            if all(
                len(part)
                and part.nunique() == 2
                and int(part.value_counts().min()) >= config.min_class_rows
                for part in (
                    train.iloc[left][contract.target],
                    train.iloc[right][contract.target],
                )
            )
        ]
    if len(folds) < 2 or (family == "anomaly" and source == "OPERATIONAL"):
        return {}, []

    def score_trial(trial):
        params = parameters(trial, name)
        values = []
        for step, (left, right) in enumerate(folds):
            if monotonic() >= deadline:
                raise optuna.TrialPruned()
            prior, future = train.iloc[left], train.iloc[right]
            model = fit(name, family, contract, config, prior, params)
            predicted = scores(model, contract, family, future)
            outcome = metrics(
                family,
                contract,
                future,
                predicted,
                config.classification_threshold,
                source,
            )
            value = objective(family, outcome)
            if value is not None:
                values.append(value)
                trial.report(float(np.mean(values)), step)
                if trial.should_prune():
                    raise optuna.TrialPruned()
        if len(values) != len(folds):
            raise optuna.TrialPruned()
        return float(np.mean(values))

    study = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=config.seed))
    study.optimize(
        score_trial,
        n_trials=config.trials,
        timeout=max(0, deadline - monotonic()),
        catch=(ValueError,),
    )
    trials = [
        {
            "number": item.number,
            "status": item.state.name,
            "value": item.value,
            "params": item.params,
        }
        for item in study.trials
    ]
    completed = [item for item in trials if item["status"] == "COMPLETE"]
    return (study.best_params if completed else {}), trials


def train_models(dataset, family, config, *, baselines_only=False):
    start = monotonic()
    deadline = start + config.timeout_seconds
    source = dataset.registration["source_type"]
    contract = dataset.contract
    rows = eligible(dataset.frame, contract, supervised=family != "anomaly")
    parts = {
        name: rows.loc[rows.split.eq(name)] for name in ("train", "validation", "test")
    }
    train, validation, test = parts.values()
    if len(train) < config.min_train_rows or validation.empty or test.empty:
        raise Unavailable(
            "Insufficient eligible observations across chronological partitions"
        )
    if family == "expiry-risk":
        for name, subset in (("train", train), ("validation", validation)):
            counts = subset[contract.target].value_counts()
            if len(counts) < 2 or int(counts.min()) < config.min_class_rows:
                raise Unavailable(f"Insufficient expiry target diversity in {name}")
    if family == "demand" and (
        train[contract.target].astype(float).lt(0).any()
        or validation[contract.target].astype(float).lt(0).any()
    ):
        raise Unavailable("Confirmed demand contains negative targets")
    comparisons = []
    best = None
    unlabeled_anomaly = family == "anomaly" and source == "OPERATIONAL"
    algorithms = (*BASELINES[family], *(() if baselines_only else ALGORITHMS[family]))
    for name in algorithms:
        if monotonic() >= deadline:
            comparisons.append({"algorithm": name, "status": "time-budget-exhausted"})
            continue
        began = monotonic()
        try:
            params, trials = (
                ({}, [])
                if name in BASELINES[family]
                else tune(name, family, contract, config, train, source, deadline)
            )
            if monotonic() >= deadline:
                comparisons.append(
                    {
                        "algorithm": name,
                        "status": "time-budget-exhausted",
                        "trials": trials,
                    }
                )
                continue
            model = fit(name, family, contract, config, train, params)
            trained = monotonic()
            predicted = scores(model, contract, family, validation)
            threshold = threshold_for(
                family, model, contract, config, train, validation, predicted
            )
            outcome = metrics(
                family, contract, validation, predicted, threshold, source
            )
            quality = objective(family, outcome)
        except (ImportError, ValueError, FloatingPointError) as error:
            comparisons.append({"algorithm": name, "status": type(error).__name__})
            continue
        row = {
            "algorithm": name,
            "validation": outcome,
            "parameters": params,
            "trials": trials,
            "objective": quality,
            "threshold": threshold,
            "training_seconds": trained - began,
            "validation_seconds": monotonic() - trained,
        }
        comparisons.append(row)
        if unlabeled_anomaly and name == (
            "movement-iqr" if baselines_only else "isolation-forest"
        ):
            best = row, model
        if quality is not None and (best is None or quality < best[0]["objective"]):
            best = row, model
    if best is None:
        raise Unavailable("No model has a defined validation selection metric")
    selected, model = best
    final = {"status": "reserved"}
    if not baselines_only:
        predicted = scores(model, contract, family, test)
        final = metrics(
            family, contract, test, predicted, selected["threshold"], source
        )
    return (
        model,
        {
            "selected": selected,
            "selection_reason": (
                "Prespecified unlabeled anomaly scorer"
                if unlabeled_anomaly
                else "Best validation objective, with candidate order breaking ties"
            ),
            "comparison": comparisons,
            "test": final,
            "seconds": monotonic() - start,
            "dataset_version": dataset.registration["version"],
            "source_type": source,
            "partitions": {name: len(part) for name, part in parts.items()},
            "class_counts": {
                name: {
                    str(label): int(count)
                    for label, count in part[contract.target].value_counts().items()
                }
                for name, part in parts.items()
            }
            if family in {"expiry-risk", "anomaly"}
            else {},
            "eligible_for_activation": (
                not baselines_only and objective(family, final) is not None
            ),
        },
        train,
    )
