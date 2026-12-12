# Private deployment
```mermaid
flowchart LR
  Browser -->|loopback 8080| Nginx
  Nginx -->|/api/v1| API
  Migration --> DB[(PostgreSQL 16 + vector)]
  API --> DB
  API -->|read| Models
  API --> Datasets
  Trainer --> Models
  Trainer --> Datasets
  Trainer --> DB
  Trainer --> MLflow
  Grafana --> Prometheus -->|internal metrics| API
  n8n --> WorkflowDB
```
The demo starts db, migrate, api and web. Only web binds a host port.
The migration process holds an advisory lock and checks the revision and vector.
The API has one process, a private network and no published port. The optional
services share this trust boundary. Segment them further before multi-tenant use.
Volumes belong to the Compose project. Never mount a workstation PGDATA directory.
Automation has a dedicated database and encryption key. Choose exactly one scheduler
after #37. No scheduled workflow or external notification is enabled by setup.
