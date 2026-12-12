# Local n8n setup

The Compose profile in `automation/n8n/config` pins n8n to
[2.50.9](https://github.com/n8n-io/n8n/releases/tag/n8n%402.50.9). Docker and n8n
were unavailable during development. Runtime import and execution are tracked in
[#37](https://github.com/akshaykaygude/inventra-ai/issues/37).

Create an untracked `.env` from the example and provide a unique PostgreSQL
password and encryption key. Keep the key with the instance backups. Inspect the
resolved Compose configuration locally and avoid sharing it. Start the profile
with `docker compose up -d` after confirming local Docker access. Complete
owner setup at `http://localhost:5678`. This editor must remain loopback-only.

Import each JSON workflow and keep it inactive. Edit both HTTP Request nodes to
use the approved test backend and source. The examples use
`host.docker.internal` for Windows Docker Desktop. A host API bound strictly to
loopback may require running the API in a private container network instead.
Create an HTTP Header Auth credential with an Authorization header containing
the scoped bearer token. Select it in both HTTP nodes. Use protected transport
for any connection outside the isolated development host.

Manual Trigger runs once from the editor. Schedule Trigger proposes the cron
schedule but requires explicit workflow activation. The HTTP Request calls
Inventra. An If node routes a failed result to Stop And Error. Configure an
instance-local Error Trigger workflow after verifying import and credential
binding. Keep the error workflow internal and free of external notifications.
