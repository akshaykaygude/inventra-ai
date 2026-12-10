# Data engineering requirements

Extract minimized operational records and maintain a separate analytics schema.
Use a repeatable-read snapshot, explicit source column contracts and bounded
fetches. Incremental extracts replay an overlap window and keep a timestamp
and UUID watermark per source. Refresh draft items and other sources that can
lose records. Periodic full refresh reconciles changes outside the overlap.
Deterministic synthetic sources use an isolated adapter and never write
operational tables.

Validate source structure, keys and business arithmetic. Record critical
failures and freshness and coverage warnings as structured counts. Publish
dimensions and facts in one PostgreSQL transaction. Current dimensions
describe the state observed by the pipeline. Historical physical stock comes
from reconciled immutable movements. Eligibility is available only for
captured snapshots or explicit simulation observations.

Build demand, expiry-risk, supplier-performance and movement-anomaly
datasets with separate targets and input lists. Use only records available
at the declared prediction time, retain missing observations, and mark
censored targets. Use globally chronological splits with target-window
purging. Write versioned Parquet and checksum manifests. Track run status,
watermarks, validation results and dataset versions. The CLI executes the
pipeline and Admin APIs read monitoring metadata. Models are outside scope.

Operational records are business data, synthetic records are fictional,
analytical facts are derived observations, and feature datasets are inputs
for subsequent model development. Source provenance must survive each stage.
Exclude authentication material, customer contact data and free text
unnecessary for analytics.

## Analytical tables

All dimensions and facts are scoped by source type. The dimensions cover
categories, products, suppliers, warehouses, storage locations and batches.

| Fact | Grain and primary source |
| --- | --- |
| `fact_stock_movements` | Movement line from the immutable stock transaction ledger |
| `fact_purchase_receipts` | Posted goods receipt line with its order and supplier |
| `fact_sales_dispatches` | Posted dispatch line with its order and stock movement |
| `fact_daily_demand` | Product, warehouse and business date from confirmed sales demand and posted dispatches |
| `fact_inventory_daily_snapshot` | Product, warehouse and business date from the reconciled movement ledger |
| `fact_batch_expiry_snapshot` | Batch, product, warehouse and business date from the stock ledger and captured batch state |

## Feature datasets

| Dataset | Observation | Target or use |
| --- | --- | --- |
| Demand forecasting | Product and warehouse on a business date | Future confirmed demand |
| Expiry risk | Batch and warehouse on a snapshot date | Positive physical stock on the day after expiry |
| Supplier performance | Confirmed purchase order line | Subsequent delivery and lead-time outcomes |
| Inventory anomaly | Recorded stock movement | Synthetic anomaly label when available |

Each bundle's manifest is the versioned contract for feature columns, target
columns, and split metadata.
