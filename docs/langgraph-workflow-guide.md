# LangGraph workflow guide

```mermaid
flowchart TD
  START --> Validate --> Intent --> Planning
  Planning -->|Ready tasks| Wave
  Planning -->|Empty or invalid plan| Aggregate
  Wave -->|Pending tasks within budget| Wave
  Wave -->|Finished or blocked| Aggregate
  Aggregate --> Recommendations --> Safety
  Safety -->|Advice available| Approval
  Safety -->|No advice| Final
  Approval --> Final --> END
```

A node reads state and returns an update. The graph schedules independent specialists in a bounded wave. Procurement waits for planned inventory and forecasting tasks. The graph counts tool attempts and uses a LangGraph recursion limit. Missing evidence is retained as an error category and can yield a partial run.

Use the `graph` CLI command to export the graph as Mermaid.
