# Model rollback
Freeze promotion and preserve prediction IDs, the current deployment and the
last validated version for the same source and family. Check source identity,
current schema, dependency versions and stored SHA-256. Repeat the original review
on representative current data. If incompatible, leave the current version in
place or have an Admin retire it and suspend inference.

Use the authenticated POST /api/v1/ml/models/{model_id}/activate with the original
source_type. A replacement closes the previous interval and records retirement and
activation in one transaction. Inspect deployment history, verify a single active
version, run a scoped prediction and record the decision. Never edit history or
substitute a binary in place. A noisy drift signal alone cannot authorize rollback.
