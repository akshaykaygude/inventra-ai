# Agentic AI architecture

The Supervisor classifies a request, plans bounded work and coordinates eight specialists. Deterministic runs use rules and established business services. Optional LLM-assisted runs use the DEV-022 provider to classify intent into a fixed catalog. Both modes build and validate the task plan on the server. A provider failure yields a failed run with a categorized limitation.

```mermaid
flowchart LR
  Admin --> Supervisor
  Supervisor --> Specialists
  Specialists --> Tools
  Tools --> Evidence
  Evidence --> Recommendations
  Recommendations --> Approval
  Approval --> Summary
```

The agents extra uses LangGraph 1.3.2 or later in the 1.x series and its PostgreSQL checkpoint package 3.3 or later in the 3.x series with psycopg 3. The graph uses the supported state, interrupt, and synchronous durability interfaces. The existing psycopg binary extra supports Windows and Linux.

The REST endpoint and CLI run synchronously. A restart can recover a persisted checkpoint. An operator explicitly resumes a run or submits the same idempotency key to retry an interrupted start. Limits apply to graph supersteps, tool attempts, parallel specialists, response size, and database statement time. Local model loading and prediction work can finish after their cooperative deadline. The collector discards late results.
