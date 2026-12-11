# Multi-agent collaboration

Independent tasks can run in parallel. Each task has an ID, specialist, goal, tool allowlist, dependencies, expected output, budget and persisted status. The Supervisor validates dependencies with a topological sort. Results are merged by task ID. Multiple results and conflicting evidence remain visible to the reviewer.

Replenishment uses a product and warehouse scope. Trigger review when eligible stock is at or below the reorder point. Calculate maximum stock minus eligible stock minus outstanding confirmed or partially received inbound stock. Apply the eligible supplier minimum only to a positive requirement. The deterministic rule requires one active supplier mapping, complete inbound evidence and consistent units. The example 20 eligible, 50 reorder point, 100 maximum, 30 inbound and 10 minimum produces 50 units. Missing targets or ambiguous supplier terms prevent a numerical recommendation.

Supplier comparison groups by currency. The default score weights lowest comparable price at 30%, on-time delivery at 50% and measured lead time at 20%. A supplier needs at least three dated receipts and an observed lead time to receive a combined score. Delay predictions appear as additional evidence.
