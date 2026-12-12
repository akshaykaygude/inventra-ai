# Automation authentication

Use a randomly generated service secret with at least 32 bytes of entropy.
Store only its SHA-256 digest in server settings. The bearer credential is
`key-id.secret`. Set `INVENTRA_AUTOMATION_CREDENTIALS` to a JSON object keyed
by credential ID. Each value contains `identity`, `secret_digest`, `scopes`,
`permissions`, `expires_at`, and optionally `revoked`. A permission is
`automation:WF-001:run`, for example. Use explicit time zones in expiration
timestamps.

Rotate by adding a new key ID for the same service identity, moving the n8n
credential to the new key, and revoking or removing the old one. Preserve the
identity to retain run ownership. Do not reuse Admin credentials as n8n
credentials. Human approval continues to require the existing Admin endpoint.

Use the optional service-to-Admin ownership mapping to direct service-created
alerts and share service-owned reports with the designated Admin.
