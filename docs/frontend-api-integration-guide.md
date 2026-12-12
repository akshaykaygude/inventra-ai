# Frontend API integration

The Axios client uses the same origin, attaches the current memory-only token,
and applies a request timeout. TanStack Query passes request cancellation
signals and scopes keys to the selected source. Operational-only catalog and
stock views are unavailable in synthetic mode.

Run `python frontend/scripts/generate_contract.py` after changing operations
or request schemas. The curated view catalog determines what the browser
offers. The generated file captures fields, decimal types, required
parameters, upload encoding, and idempotency headers. Multipart is not used
for document ingestion because the current backend expects original file bytes
and an explicit filename query parameter.

Downloads use authenticated Blob requests. API errors remain visible and
backend responses determine the actual result. Use the active record version
and checksum for advisory decisions.
