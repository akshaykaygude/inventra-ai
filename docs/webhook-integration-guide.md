# Signed automation webhooks

Send a scoped bearer credential and POST a typed JSON payload to
`/api/v1/automation/webhooks/{workflow_id}`. Require `X-Event-Id`,
`X-Timestamp` as Unix seconds, and `X-Signature` as `sha256=` followed by
the lowercase HMAC-SHA256 digest. Sign the UTF-8 prefix
`workflow-id.event-id.timestamp.` followed by the original request bytes.
Compute the signature after serializing the payload.

Bodies are streamed and rejected above the configured limit. The server checks
timestamp tolerance, validates the HMAC and service scope, and records the event
in PostgreSQL before executing. Replay of a recorded event returns HTTP 409.
Keep the signing key on the caller and backend only.
