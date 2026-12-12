# Automation API

Under `/api/v1/automation`, active Admins can list and configure workflows,
submit manual runs, inspect their run history and events, retry eligible runs,
manage notifications and preferences, acknowledge their alerts, and download
their reports. Source-specific reads use `source=operational` or
`source=synthetic`.

Submit `POST /workflows/WF-001/run` with JSON `{"source":"operational"}` and an
`Idempotency-Key` header. WF-003 accepts `product_id` and `warehouse_id`.
WF-005 and WF-007 accept a bounded `subjects` array defined by the existing
inference contract. Inspect `GET /workflows/{workflow_id}` for the input schema.

Machines use `POST /service/workflows/{workflow_id}/run` and
`GET /service/runs/{run_id}`. The latter also requires the workflow ID and source
as query parameters. A machine can only read runs attributed to its identity.
Use the scheduled query flag for submissions from the Schedule Trigger.
