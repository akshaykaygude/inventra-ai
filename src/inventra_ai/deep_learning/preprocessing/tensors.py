"""Serializable training-only numeric transforms and categorical dictionaries."""

import numpy as np

from inventra_ai.ml.datasets.load import Unavailable, features


def fit_tabular(rows, contract):
    inputs = checked_features(rows, contract)
    medians, means, scales, categories = {}, {}, {}, {}
    for name in contract.numeric:
        values = inputs[name]
        medians[name] = float(values.median()) if values.notna().any() else 0.0
        valid = values.fillna(medians[name])
        means[name] = float(valid.mean())
        scales[name] = float(valid.std(ddof=0)) or 1.0
    for name in contract.categorical:
        categories[name] = sorted(set(inputs[name].dropna().astype(str)))
        if len(categories[name]) > 64:
            raise Unavailable("Categorical tensor feature exceeds cardinality limit")
    return {
        "medians": medians,
        "means": means,
        "scales": scales,
        "categories": categories,
    }


def tabular(rows, contract, state):
    inputs = checked_features(rows, contract)
    columns = []
    for name in contract.numeric:
        values = inputs[name]
        normalized = values.fillna(state["medians"][name]) - state["means"][name]
        columns.extend((normalized / state["scales"][name], values.isna()))
    for name in contract.categorical:
        columns.extend(
            inputs[name].eq(value).fillna(False) for value in state["categories"][name]
        )
    return finite(np.column_stack(columns))


def tabular_names(contract, state):
    names = [label for name in contract.numeric for label in (name, name + "_missing")]
    return names + [
        f"{name}={value}"
        for name in contract.categorical
        for value in state["categories"][name]
    ]


def finite(values):
    values = np.asarray(values, dtype=np.float32)
    if not np.isfinite(values).all():
        raise Unavailable("Non-finite tensor input")
    return values


def checked_features(rows, contract):
    numeric = rows[list(contract.numeric)].astype(float).to_numpy()
    if np.isinf(numeric).any():
        raise Unavailable("Infinite numeric feature")
    return features(rows, contract)


def sequences(values, state):
    return finite((values - state["mean"]) / state["scale"])[..., None]
