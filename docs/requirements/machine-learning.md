# Machine learning requirements

| Family | Prediction time and grain | Target and eligible population | Intended use |
| --- | --- | --- | --- |
| Demand | Before the target business date, by product, warehouse and unit | Confirmed demand on that date. Train on observed rows and start with a one-day forecast. | Review stock coverage |
| Expiry risk | Batch snapshot date, by batch, product, warehouse and unit | Positive stock on the day after expiry. Train on unexpired snapshots with an observed outcome and exclude censored rows. | Review batches for potential exposure |
| Supplier delay | Purchase-line confirmation | Days between expected delivery and completed receipt. Train on completed lines with an expected date. Negative values indicate early delivery. | Review potential order delays |
| Anomaly | At movement recording | Score recorded movements against historical movement patterns. Only injected synthetic labels support labeled evaluation. | Prioritize ledger review |

All predictions are advisory. They may inform reviews while existing controls govern stock, ordering, suppliers, expiry policy and dispensing. Synthetic evaluation measures behavior on fictional data. Operational promotion requires verified operational outcomes and explicit Admin approval.

Load source-scoped DEV-018 dataset registrations and verify manifest and artifact integrity. Use point-in-time feature allowlists and apply chronological validation with target-window purging. Fit preprocessing and tune baselines and candidates within training folds. Select models and thresholds without using the reserved final test partition. Record unavailable histories, censored targets, and undefined metrics.

Track experiments locally and keep deployment state in the application registry. Persist trusted versioned artifacts with checksums and source provenance. Require explicit activation and record prediction history. Bound prediction batches and training resources. Monitor freshness, missing features, distribution drift and outcome-based performance when verified outcomes exist. Model explanations describe prediction contributions.
