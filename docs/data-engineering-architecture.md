# Data engineering architecture

```mermaid
flowchart LR
    O[Operational PostgreSQL] --> E[Repeatable-read extraction]
    S[Seeded simulation] --> E
    E --> V[Projected source validation]
    V --> T[Star transformation and reconciliation]
    T --> P[Transactional analytics publication]
    T --> F[Temporal feature builders]
    F --> B[Verified Parquet bundle]
    B --> P
    P --> M[Admin monitoring and CLI status]
```

Measurements use Decimal quantities and prices through source normalization and analytical storage. Derived statistics use floating-point arithmetic. Current dimensions represent the master data observed by the run. The movement ledger reconstructs physical inventory only where its chain reconciles. Operational eligibility and lifecycle classification require a capture. Synthetic history can use simulation observations.

Mutable sources replay a configurable timestamp overlap and use UUIDs to order ties. Sources with deletions or insufficient markers are reread. A periodic full refresh reconciles changes older than the overlap. Timestamp cursors cannot establish commit order the way CDC can. The pipeline advances cursors only after committing validated output.

See the [lineage](data-lineage.md), [analytics ERD](analytics-erd.md), and [runbook](data-pipeline-runbook.md).
