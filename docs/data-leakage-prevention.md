# Data leakage prevention

Use the manifest feature allowlist. The same Parquet file also contains targets, identifiers, diagnostics and split membership. Demand features exclude the observation day's confirmed and fulfilled quantities. Supplier history excludes completions available on or after the prediction day. Movement aggregates exclude observations at the same timestamp. Historical batch fields depend on captured or simulated state and reconciled ledger history.

Dates are sorted globally within each dataset, independent of entity, and split using the configured fractions. Defaults are 70% training, 15% validation and 15% testing, subject to available dates. If a training or validation target reaches the next split, its row is marked purged. Exclude purged rows and unavailable targets from supervised training. Datasets with fewer than three observation dates contain only a training slice.

Operational missing demand remains unavailable. Simulated coverage distinguishes observed zero demand from missing records. Anomaly labels are available only for injected simulation ground truth. Keep source types separate throughout evaluation.
