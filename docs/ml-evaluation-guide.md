# Temporal evaluation

The loader verifies chronological partitions and checks that supervised target windows finish before the next partition. Missing targets, censored outcomes and rows without required history are excluded. Optuna fits every fold independently and uses an expanding global calendar. Training outcomes reaching the fold validation start are purged.

Compare candidates and baselines on the same validation rows. Where scores tie, the first baseline or simpler configured candidate remains preferred. Expiry thresholds maximize F1 on validation. Anomaly thresholds use training score quantiles. The selected model alone is evaluated on held-out test data. An undefined selection metric leaves the model unavailable.

Demand metrics include MAE, RMSE, WAPE, bias and R² by unit. Product and warehouse slices require at least seven rows. Supplier metrics include MAE, RMSE, median absolute error and signed bias. Expiry evaluation includes precision, recall, F1, PR-AUC, ROC-AUC, the confusion matrix and Brier score. Single-class ranking metrics and zero-volume WAPE are unavailable.

Operational deployment requires a prespecified test acceptance limit in configuration and a test sample at least as large as the configured training minimum. Demand uses maximum mean unit WAPE, supplier delay uses maximum MAE, and expiry uses minimum PR-AUC. Set these limits before examining test results. Synthetic results only measure the fictional simulation.
