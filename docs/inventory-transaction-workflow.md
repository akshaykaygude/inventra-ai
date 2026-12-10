# Inventory posting workflow

```mermaid
flowchart TD
    A[Authenticate active Admin and validate command] --> B[Claim Admin and operation idempotency key]
    B --> C{Already posted?}
    C -->|Same fingerprint| D[Return original transaction with HTTP 200]
    C -->|Different fingerprint| E[Return HTTP 409]
    C -->|New key| F[Lock product and storage scope]
    F --> G[Validate eligibility and quantity]
    G --> H[Lock balances and consume or add receipt layers]
    H --> I[Write immutable movement entries]
    I --> J[Commit changes together and return HTTP 201]
    F -. Failure .-> K[Roll back claim, balances, layers and ledger]
    G -. Failure .-> K
    I -. Failure .-> K
```

The product lock serializes stock posting against product and batch lifecycle
changes. Explicit bin operations lock warehouse IDs, zone IDs and bin IDs in
ascending order within each level. Warehouse allocation holds the warehouse lock
to serialize all changes to its location hierarchy. Balance and layer writes
follow the parent locks. Product and location lifecycle operations evaluate
positive-stock guards under those same locks. Retry only PostgreSQL errors that
confirm a rollback, with at most three total attempts.

Normal receipt, issue and transfer operations require eligible stock and
locations. A controlled quarantine receipt requires
`controlled_quarantine: true`, a quarantined batch, and a QUARANTINE zone.
A controlled relocation requires `controlled_relocation: true` and a
QUARANTINE, DAMAGED, or RETURNS destination. These actions preserve batch
lifecycle. Negative adjustments with a documented reason can reconcile blocked
stock at active locations.

Receipt and positive adjustment movements establish provenance. A transfer
debits layers oldest first and credits their original movement IDs to the
destination. FEFO selects eligible batch and balance layers by expiry,
manufacturing date, batch creation time, and batch UUID, then receipt chronology.
FIFO for products that do not require expiry tracking uses origin movement time
and UUID across the warehouse. Preview uses the same ordering and does not
reserve stock. Posting computes the plan again under transaction locks.
