# Analytics reporting guide

Run the DEV-018 pipeline and point `INVENTRA_ANALYTICS_CONFIG` at a server-controlled configuration file if custom reporting thresholds or a Parquet root are needed. The optional `business_timezone` should match the operational business timezone. The [example configuration](../configs/analytics/example.toml) sets dates, limits, classification rules and freshness. The API and CLI read the configured application PostgreSQL database.

```powershell
python -m inventra_ai.analytics.cli dashboard --source SYNTHETIC --from 2025-01-01 --to 2025-03-06
```

Exports support executive, sales, inventory, expiry, supplier, procurement, ABC-XYZ, slow-moving and dead-stock reports. Request `format=csv` or `format=xlsx`. CSV includes context columns and uses UTF-8 with BOM. Excel includes a metadata sheet and named data sheet. Decimal numbers are represented with exact decimal text. Text that resembles spreadsheet formulas is escaped. If the row cap is reached, narrow the window and dimensions.

EDA summarizes selected Parquet versions, missing and duplicate values, target distributions, outliers, and correlations. It checks the registry, manifest and checksum before reading. Numeric distributions are grouped by available unit and currency and exclude money fields from floating-point statistics. Descriptive variance and deviations use population conventions. Pearson and Spearman use finite paired rows and require nonconstant samples. IQR flags use fences 1.5 times the IQR beyond the quartiles. Full exploration is separate from training-partition summaries. Interpret statistical associations and outliers as descriptive evidence.

A successful refresh can cover a historical simulation interval. Freshness measures publication age, and `observed_through` reports the date horizon separately. Validate recovery and data coverage before interpreting missing values. See the [metric catalog](analytics-metric-catalog.md) for denominators and snapshot limits.
