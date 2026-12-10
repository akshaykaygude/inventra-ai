# Business intelligence API

Every endpoint below is an active-Admin GET under `/api/v1/analytics`. Send `Authorization: Bearer <token>` and an explicit `source_type=OPERATIONAL` or `source_type=SYNTHETIC`. The envelope includes inclusive dates and selected source, freshness, publication run ID, schema version, and failed quality counts.

| Domain | Paths |
| --- | --- |
| Executive | `/dashboard`, `/kpis` |
| Sales | `/sales/summary`, `/sales/trends`, `/sales/products` |
| Inventory | `/inventory/summary`, `/inventory/trends`, `/inventory/stockouts`, `/inventory/slow-moving`, `/inventory/dead-stock` |
| Expiry | `/expiry/summary`, `/expiry/calendar` |
| Procurement and suppliers | `/procurement/summary`, `/procurement/trends`, `/suppliers/performance` |
| Warehouses and movements | `/warehouses/performance`, `/stock-movements/summary` |
| Segmentation | `/segmentation/abc`, `/segmentation/xyz`, `/segmentation/abc-xyz` |
| Exploration | `/statistics`, `/eda/{dataset_id}`, `/charts/{chart_type}` |
| Export | `/reports/{report_type}/export` |

Use ISO dates in `date_from` and `date_to`. With no end date, the default is the latest publication observation date. Product, category, and warehouse filters constrain facts where those dimensions apply. Supplier filters apply to purchase and supplier analytics. Currency filters apply to monetary facts and confirmation cohorts, while physical stock and movement measures retain their native units. EDA uses the registered dataset version and optional `training_only=true`; its shape describes that artifact or partition.

Use `grain=day|week|month` for sales, procurement and movement trends, and `basis=sales|receipts` for ABC. Collections accept `page` and `page_size` up to 200. Statistical fields are `demand`, `fulfilled`, `physical`, `eligible`, `lead_time`, and `movement`. Chart types are `line`, `bar`, `stacked-bar`, `donut`, `histogram`, `box`, `correlation`, `abc-pareto`, `abc-xyz`, and `expiry-timeline`. Where axes require it, filter to one compatible currency and unit. Oversized reports and invalid parameters return 422. A version outside the requested source returns 404.
