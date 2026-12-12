# Automation architecture

n8n owns trigger orchestration. Inventra owns execution, access checks, alerts,
reports, and audit records. The two applications have separate database access.

```mermaid
flowchart LR
  Admin -->|Admin JWT| API[Inventra automation API]
  n8n -->|Scoped credential| API
  API --> Runs[(Automation PostgreSQL schema)]
  API --> Services[Inventory, analytics, pipeline, inference and agents]
  Services --> Review[Admin approval inbox]
  n8n --> Store[(Dedicated n8n PostgreSQL)]
```

Runs reserve a durable record before executing synchronously in the request.
The scheduler does not execute business logic. PostgreSQL advisory locks limit
concurrent runs and prevent overlapping execution of the same workflow and source.
