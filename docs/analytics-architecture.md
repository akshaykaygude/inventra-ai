# Business intelligence architecture

```mermaid
flowchart LR
    O[(Operational projections)] --> ETL[DEV-018 publication]
    S[Fictional simulation] --> ETL
    ETL --> A[(Analytics facts and source cache)]
    ETL --> P[Versioned Parquet and manifests]
    A --> R[Source-scoped repository]
    R --> M[Business metrics and segmentation]
    P --> E[Verified EDA]
    M --> D[Dashboard and report APIs]
    M --> C[Plotly specifications]
    M --> X[CSV and XLSX exports]
    E --> D
    Admin[Active Admin JWT] --> D
    Admin --> C
    Admin --> X
```

The repository reads a repeatable-read, read-only PostgreSQL transaction per report. Every fact, dimension, source-cache join, and dataset lookup uses the selected source. PostgreSQL aggregates posted amounts and receipt quantities by keys. The service applies coverage and segmentation rules within bounded materialized result sets. Pagination applies to report collections, and chart limits apply to plotted data. Requests have a database statement timeout. No schema or CI workflow change is needed.

The same service powers the CLI and exports. EDA resolves a dataset registry UUID, verifies manifest and Parquet checksums, and applies a row cap. Dataset paths and directory roots are server configuration. All exports are generated in memory. Claims about operational data are constrained by the underlying publication's freshness and historical coverage.

See the [metric catalog](analytics-metric-catalog.md), [API guide](analytics-api-guide.md), and [reporting guide](analytics-reporting-guide.md).
