# Deep learning requirements

| Family | Prediction instant | Target and eligibility | Use |
| --- | --- | --- | --- |
| Demand | End of the day before the forecast, per product, warehouse and unit | Next-day confirmed quantity with contiguous observed demand history | Stock planning review |
| Expiry | Batch snapshot | Uncensored stock exposure on the day after expiry | Batch review |
| Supplier | Purchase-line confirmation | Signed delay of completed delivery with prior supplier history and an expected date | Delivery planning |
| Anomaly | Movement posting | Reconstruction error against a historical reference population | Ledger review |

All outputs are advisory. Reuse registered DEV-018 features and chronological boundaries. Fit tensor transforms within training partitions. Compare neural variants with classical estimators and naive baselines on the same eligible observations. Reserve a new holdout only when its outcome dates were unavailable to previous experiments. Label other comparisons exploratory.

Use PyTorch forward and backward propagation with task-specific losses, regularization, bounded optimization and early stopping. Record epoch metrics in local TensorBoard and evaluation provenance in MLflow. Register immutable state dictionaries with verified checksums. Require explicit Admin activation through the shared registry and retain immutable prediction history. Compare eventual verified outcomes and track feature or score drift.
