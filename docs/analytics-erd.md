# Analytics ERD

```mermaid
erDiagram
    dim_category ||--o{ dim_product : categorizes
    dim_product ||--o{ dim_batch : identifies
    dim_warehouse ||--o{ dim_storage_location : contains
    dim_storage_location ||--o{ fact_stock_movements : locates
    dim_product ||--o{ fact_stock_movements : identifies
    dim_supplier ||--o{ fact_purchase_receipts : supplies
    dim_batch ||--o{ fact_batch_expiry_snapshot : identifies
    dim_date ||--o{ fact_stock_movements : dates
    dim_date ||--o{ fact_purchase_receipts : dates
    dim_date ||--o{ fact_sales_dispatches : dates
    dim_date ||--o{ fact_daily_demand : dates
    dim_date ||--o{ fact_inventory_daily_snapshot : dates
    dim_date ||--o{ fact_batch_expiry_snapshot : dates
    pipeline_runs ||--o{ data_quality_results : records
    pipeline_runs ||--o{ dataset_versions : publishes
```

The date dimension is deterministic and shared. Other dimensions and facts use source type with source UUIDs or composite business keys. The [fact grains](requirements/data-engineering.md#analytical-tables) and [SQLAlchemy contracts](../src/inventra_ai/data_engineering/contracts/analytics.py) define the full schema. Pipeline watermarks and the source cache support incremental replay.
