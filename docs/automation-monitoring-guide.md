# Monitoring automation

Use the monitoring summary for run counts by status and retry totals within
your Admin and source scope. Use the run detail and execution events to inspect
start and finish timestamps, outcome, and a recorded n8n execution ID.

Scheduler health is unknown from the backend. Query the isolated n8n readiness
endpoint or check Compose health when operating the scheduler. A previous
successful run only describes that run. Use source-scoped pipeline status and
the model monitor to check input freshness before investigating a failed or
skipped forecast.
