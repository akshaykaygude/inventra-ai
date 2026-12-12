# Automation runbook

Validate configuration with `python -m inventra_ai.automation.cli validate-config`.
Validate the ten exports with
`python -m inventra_ai.automation.cli validate-exports automation/n8n/workflows`.
For Admin operations, set a short-lived `INVENTRA_AUTOMATION_CLI_TOKEN`
and run `python -m inventra_ai.automation.cli --source operational run WF-001
--key fictional-test-once` against a local test server. The CLI also supports
`workflows`, `inspect`, `retry`, `alerts`, `notifications`, `reports`, and
`monitoring/summary`.

Explicitly enable the application and test workflow on the isolated backend.
Use a fictional database and the demo environment template. Keep n8n recurrence
inactive. Do not configure external delivery.

Use the same key when checking a submitted run. A synchronous process
interruption can leave the record pending. Inspect its age and upstream state
before recovery. Pipeline and agent operations can commit independently, so
the retry endpoint rejects them. Eligible transient database failures may
be retried after exponential backoff on the same run ID. The same endpoint
can recover stale pending records for workflows whose effects share the
execution transaction. Retry and recovery are operator initiated.

```mermaid
sequenceDiagram
  participant Trigger
  participant Inventra
  participant DB as PostgreSQL
  Trigger->>Inventra: Submit scope and idempotency key
  Inventra->>DB: Reserve run or return existing run
  Inventra->>DB: Lock workflow and execution slot
  Inventra->>DB: Store outcome and audit events
  Inventra-->>Trigger: Run ID and status
```
