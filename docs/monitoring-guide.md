# Operations signals
Core liveness is /api/v1/health and readiness is /api/v1/health/ready.
An optional model, provider or scheduler outage does not gate stock operations.
Probe provider configuration through the authenticated workspace and use only
authorized fictional requests to check inference. Check publication timestamps
by source, automation status and the latest model monitoring result. A missing
result is unknown. Verify model bytes via the monitor CLI after restoration.

INVENTRA_METRICS=1 is for a single private API process. Never expose its port.
Requests get server-generated correlation IDs. Structured response logs contain
time, severity, service, bounded request class and HTTP status. Workflow transitions
include run ID. No paths, headers, query values or payloads enter these events.
Compose rotates three 10 MB log files per service. Restrict daemon and log access.

The collector groups rows over one hour and exposes the last successful pipeline
time by source. Zero timestamp means no publication. Prediction counters count
HTTP requests including batches, not individual rows. A scrape failure may mean
database or schema trouble. Inspect readiness and migration status first.
