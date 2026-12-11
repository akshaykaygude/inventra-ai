# Agentic AI requirements

The Supervisor coordinates eight specialists covering inventory, expiry, forecasting, procurement, suppliers, anomalies, analytics, and knowledge. Supported reviews include replenishment, expiry mitigation, supplier selection, anomaly investigation, and a manually triggered daily business review.

Use typed plans with allowlisted tools, validated dependencies, bounded parallelism, conditional routing, and shared evidence. Preserve conflicting results and link each recommendation to its supporting evidence. Calculations use existing business services and Decimal quantities. Forecasts retain their model identity, horizon, and availability.

Require an active Admin and explicit source scope. Bind runs, conversations, and checkpoint threads to that Admin and scope. Keep operational and synthetic evidence separate. Treat submitted requests and retrieved documents as untrusted data. External transmission requires server authorization. Record the actual execution mode and provider availability.

Persist checkpoints and bounded memory. Re-fetch current business facts on new runs. Recover from transient failures within configured limits. Return partial results or abstain when evidence is stale, ambiguous, missing, or unauthorized.

Human approval applies to the exact version of an advisory recommendation. Support approval, rejection, revision requests, expiry, and cancellation. Operational records remain read-only throughout execution and resume.

Monitor runs, steps, tool outcomes, latency, retries, and safety decisions. Sanitize audit events and protect them from unauthorized edits. Evaluate deterministic orchestration separately from provider-assisted reasoning using labeled fictional scenarios.
