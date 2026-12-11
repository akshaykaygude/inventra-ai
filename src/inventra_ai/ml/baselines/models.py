"""Historical baselines fitted exclusively on eligible prior rows."""

import numpy as np

ALGORITHMS = {
    "demand": ("last-demand", "seasonal-naive", "moving-average"),
    "expiry-risk": ("prevalence", "expiry-exposure"),
    "supplier-delay": ("median-delay", "supplier-median-delay"),
    "anomaly": ("movement-iqr", "movement-deviation"),
}


class Baseline:
    def __init__(self, name):
        self.name = name
        self.state = {}

    def fit(self, frame, target):
        if self.name == "prevalence":
            self.state["mean"] = float(target.mean())
        if self.name in {"median-delay", "supplier-median-delay"}:
            self.state["median"] = float(target.median())
            self.state["suppliers"] = (
                frame.assign(_target=target.astype(float))
                .groupby("supplier_id")["_target"]
                .median()
                .to_dict()
            )
        if self.name == "movement-iqr":
            amounts = frame.movement_quantity.astype(float)
            self.state["quartiles"] = (
                amounts.groupby(frame.unit_of_measure)
                .quantile([0.25, 0.5, 0.75])
                .unstack()
                .to_dict("index")
            )
        return self

    def predict(self, rows):
        names = {
            "last-demand": "demand_lag_1",
            "seasonal-naive": "demand_lag_7",
            "moving-average": "rolling_mean_7",
        }
        if self.name in names:
            return rows[names[self.name]].astype(float).to_numpy()
        if self.name == "prevalence":
            return np.full(len(rows), self.state["mean"])
        if self.name == "expiry-exposure":
            days = rows.days_until_expiry.astype(float)
            clearance = rows.estimated_days_to_clear.astype(float)
            return (
                rows.quantity_on_hand.astype(float).gt(0)
                & (clearance.gt(days) | (days.le(7) & clearance.isna()))
            ).to_numpy(float)
        if self.name == "median-delay":
            return np.full(len(rows), self.state["median"])
        if self.name == "supplier-median-delay":
            return (
                rows.supplier_id.map(self.state["suppliers"])
                .fillna(self.state["median"])
                .to_numpy()
            )
        amount = rows.movement_quantity.astype(float)
        if self.name == "movement-deviation":
            center = rows.historical_average_movement.astype(float)
            spread = rows.historical_movement_std.astype(float).fillna(0)
            return (amount.sub(center).abs() / spread.clip(lower=1)).to_numpy()
        quartiles = rows.unit_of_measure.map(self.state["quartiles"])
        return np.asarray(
            [
                abs(quantity - q[0.5]) / max(q[0.75] - q[0.25], 1)
                if isinstance(q, dict)
                else 0.0
                for quantity, q in zip(amount, quartiles, strict=True)
            ]
        )
