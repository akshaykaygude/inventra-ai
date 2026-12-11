"""Partition metrics with explicit undefined cases."""

import numpy as np
from sklearn import metrics


def evaluate(family, actual, predicted, threshold, *, verified_labels=True):
    predicted = np.asarray(predicted, dtype=float)
    result = {"count": len(predicted)}
    if not len(predicted):
        return result
    if family == "anomaly":
        flags = predicted >= threshold
        result.update(
            score_quantiles=np.quantile(predicted, [0, 0.25, 0.5, 0.75, 1]).tolist(),
            flagged=int(flags.sum()),
        )
        if not verified_labels:
            return result
    if family in {"expiry-risk", "anomaly"}:
        valid = np.asarray(actual.notna())
        y = actual.loc[valid].astype(int)
        scores = predicted[valid]
        varied = y.nunique() == 2
        result["labeled"] = len(y)
        if len(y):
            flags = scores >= threshold
            result.update(
                precision=float(metrics.precision_score(y, flags))
                if flags.any()
                else None,
                recall=float(metrics.recall_score(y, flags)) if y.sum() else None,
                f1=float(metrics.f1_score(y, flags))
                if y.sum() or flags.any()
                else None,
                pr_auc=float(metrics.average_precision_score(y, scores))
                if varied
                else None,
                roc_auc=float(metrics.roc_auc_score(y, scores)) if varied else None,
                confusion_matrix=metrics.confusion_matrix(
                    y, flags, labels=[0, 1]
                ).tolist(),
            )
            if family == "expiry-risk":
                result["brier"] = float(metrics.brier_score_loss(y, scores))
        return result
    y = actual.astype(float).to_numpy()
    error = predicted - y
    absolute = np.abs(error)
    magnitude = np.abs(y).sum()
    result.update(
        mae=float(absolute.mean()),
        rmse=float(np.sqrt(np.mean(error**2))),
        median_absolute_error=float(np.median(absolute)),
        bias=float(error.mean()),
        r_squared=float(metrics.r2_score(y, predicted))
        if len(y) > 1 and np.var(y)
        else None,
    )
    if family == "demand":
        result["wape"] = float(absolute.sum() / magnitude) if magnitude else None
    return result
