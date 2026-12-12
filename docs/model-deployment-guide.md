# Model review and activation
Review the training run, source identity, registry version, artifact SHA-256 and
held-out report. Use inventra_ai.ml.proposals.assess with the registered model,
manifest, independent evidence and parsed configs/mlops/demo.toml. The evidence
shape is exercised in tests/mlops/test_proposals.py. Empty findings permit human
review only. The fictional defaults require 30 verified labels, evaluation within
30 days and improvement in MAE for regression or PR AUC for classification.
Reject unknown labels, censored outcomes, leakage and incomparable baselines.
These illustrative thresholds have no operational approval. Operational release
requires eligible data and an independently reviewed task policy.

An authenticated Admin selects the source and validated version in the model
workspace. Activation checks the current feature contract and registered bytes,
then restores the trusted model to verify dependencies and checkpoint structure.
The registry serializes transitions by family and source. Verify the active model
and a representative prediction with its version and explanation. Preserve the
history on retirement. Never treat a checksum as a trust decision for Joblib.

Run the existing monitor CLI from [monitoring](ml-monitoring-guide.md). Fresh
publications with sufficient new observations and detected shifts produce advisory
review reasons. Compare verified outcomes separately before passing degradation
evidence to retraining. Neither signal initiates training or activation.
