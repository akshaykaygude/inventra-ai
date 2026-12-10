# Procurement workflow

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> CONFIRMED: Validate supplier, mapping, products, warehouse and minimum
    DRAFT --> CANCELLED: Cancel with reason
    CONFIRMED --> CANCELLED: Cancel before receipt
    CONFIRMED --> PARTIALLY_RECEIVED: Post part of order
    CONFIRMED --> RECEIVED: Post entire order
    PARTIALLY_RECEIVED --> PARTIALLY_RECEIVED: Post another delivery
    PARTIALLY_RECEIVED --> RECEIVED: Receive remaining items
    PARTIALLY_RECEIVED --> CLOSED: Close remainder with reason
```

Draft prices default to supplier mapping prices. At confirmation, current
mapping price and product unit are captured, with explicit Admin overrides
retained. Source currency must match the order currency. A purchase item may
be received in multiple batches and bins in the order warehouse. Supply an
existing batch or a new batch number and supplied dates. For a new batch,
the purchase item supplies the supplier mapping.

Only posting changes inventory. One transaction writes the header, all stock
IN operations, batch registration where applicable, order quantities, and the
event. Failure on any line rolls back the entire delivery. An equivalent
request with the same Admin-scoped receipt key returns the original document
with HTTP 200. Conflicting reuse returns 409. New posts return 201.
