# Automation security boundaries

Use dedicated databases and credentials for n8n persistence. The editor is
loopback only. Configure backend URLs and destination aliases at deployment.
API payloads do not accept commands, executable code, destinations, file
paths, or connection URLs.

Service permissions apply to an allowlisted workflow and source. Admin run
history, reports, and notification state are owner-scoped. A service-appointed
replenishment reviewer is server-configured, and only an active Admin can
decide an approval. No adapter automatically changes inventory, writes a
purchase order, contacts suppliers, activates models, or decides approvals.

Keep scheduled activation, global automation enablement, individual workflow
enablement, and outbound delivery independently controlled. Do not commit
environment files, credentials, or generated reports.
