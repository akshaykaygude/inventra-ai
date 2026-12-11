# Agentic AI API

All routes under `/api/v1/agents` require an active Admin JWT. Choose `source_type=OPERATIONAL` or `SYNTHETIC` explicitly. Set it in the request body for run creation and in the query string for the other endpoints.

- List capabilities with GET on the base path, `/tools` and `/workflows`.
- Create a synchronous execution with POST `/runs` and an `Idempotency-Key` header. Use `question` and an optional explicit `workflow`. Provide `entity_id` and `warehouse_id` for scoped replenishment. Named prediction inputs go in `subjects`.
- Inspect `/runs/{id}` and its `/tasks`, `/events` and `/tool-calls` collections. POST to `/cancel` or `/resume` under the run.
- Inspect the `/recommendations`, `/approvals` and `/evaluations` collections and individual records.
- POST `{"version": 1, "checksum": "..."}` to `/approvals/{id}/approve`, `/reject` or `/request-revision`.
- Read execution counters at `/monitoring/summary`. Collection routes accept `page` and `page_size`.

CLI commands include `validate-config`, `agents`, `tools`, `workflows`, `evaluate` and `graph`. Run a JSON request with `python -m inventra_ai.agentic_ai.cli run --admin UUID --source SYNTHETIC request.json`. Inspect it with `inspect`, `tasks`, `tool-calls` or `recommendations`, replacing the file argument with the run UUID. Use the same ownership flags for `resume` and `monitoring`. The CLI assumes a trusted local operator with configured database access.
