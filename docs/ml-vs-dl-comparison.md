# Classical and neural comparisons

Train the DEV-020 naive baselines and reference estimator on the same eligible rows used by the neural candidates. Compare on globally aligned dates with the same units and targets. Demand uses mean WAPE across eligible units. Expiry and labeled anomaly use average precision. Supplier delay uses MAE.

Select within each framework on validation and keep the overall preference based on that same validation objective. Evaluate the selected representatives on the held-out partition. Existing DEV-020 test results are historical context. Comparisons are exploratory by default. For a frozen comparison, set `previously_observed_through` to the last date from prior experiments and pin the registered dataset version. Training refuses the run if its test dates overlap that cutoff. Reports include parameter counts, validation inference time, epoch history and checkpoint size.

Synthetic winners may be explicitly activated for demonstration. Operational neural checkpoints remain candidates pending a fresh operational evaluation and documented acceptance decision.
