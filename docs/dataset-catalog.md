# Dataset catalog

Each published bundle contains four Zstandard-compressed Parquet files and four JSON manifests. Quantities and prices are Arrow Decimal fields, business dates are Date32, UUIDs are strings, and instants are UTC timestamps. The manifest records the exact column types and feature allowlist.

| File | Observation and prediction time | Target |
| --- | --- | --- |
| demand_forecasting.parquet | Product and warehouse at the start of the target business day | Confirmed quantity for that day. Fulfilled quantity is a separate diagnostic. |
| expiry_risk.parquet | Product, batch and warehouse at a dated stock snapshot | Positive physical stock on the day after known expiry. Missing future snapshots censor the target. |
| supplier_performance.parquet | Purchase line at order confirmation | Actual lead time, delivery delay and on-time indicator when applicable. Incomplete delivery censors the outcome. |
| inventory_anomaly.parquet | Observed stock movement at its recorded timestamp | Explicit synthetic anomaly flag where available. |

The [feature definitions](feature-engineering.md) and [leakage rules](data-leakage-prevention.md) describe what each input represents. A version hashes the dataset name, source type, schema version, source fingerprint and Parquet checksum. A bundle identifies a run's complete artifact set. Relative paths allow the directory to be tracked with DVC or copied to another artifact store.
