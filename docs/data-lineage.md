# Data lineage

The [source data dictionary](data-dictionary.md) defines the projected columns, keys, units, money, timestamp semantics, and refresh strategy. Identifiers preserve joins without exposing contact or authentication data.

| Operational projections | Analytical destination | Dataset use |
| --- | --- | --- |
| Categories and products | Category and product dimensions | Demand group context and units |
| Suppliers and supplier mappings | Supplier and batch dimensions, receipt facts | Supplier performance |
| Warehouses, zones and bins | Warehouse and storage-location dimensions | Warehouse grain and inventory eligibility |
| Batches, lifecycle events and expiry policies | Batch dimension and expiry snapshots | Expiry risk |
| Stock transactions and balances | Movement facts and reconciled inventory and expiry snapshots | Movement anomaly, demand inventory history and expiry risk |
| Purchase headers, lines, events and goods receipts | Purchase receipt facts and confirmation-level observations | Supplier performance |
| Sales headers, lines, events and dispatches | Dispatch facts and business-day demand | Demand and sales velocity |

Operational extraction reads one repeatable-read snapshot. A committed run records source type, its source fingerprint and per-table cursors. Synthetic records use the same analytical contracts with separate provenance and add simulation observations. Each Parquet manifest links back to the producing run and records its source, watermark, feature and target fields, split boundaries and checksum.
