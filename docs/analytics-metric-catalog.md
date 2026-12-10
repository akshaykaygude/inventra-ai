# Business intelligence metric catalog

Periods include both endpoints in business dates. Week buckets begin Monday. A bucket at the beginning or end of a window can be partial. Monetary values use Decimal and sum rounded posting-line values. Currency, product where needed, and unit of measure are explicit grouping dimensions. A missing denominator or zero denominator yields null.

| Metric | Formula and source | Clock and limits |
| --- | --- | --- |
| Gross fulfilled sales value | Sum dispatch quantity × confirmed unit selling price, rounded to cents per line | Dispatch business date, per currency. Descriptive gross value. |
| Fulfilled sales quantity | Sum dispatch quantity | Dispatch date, within unit. |
| Confirmed sales demand | Sum confirmed order-line quantities from projected order history | Confirmation date. Exclude orders cancelled by report end. |
| Order fulfillment rate | Sum posted quantities through report end ÷ sum ordered quantities of qualifying confirmation cohort | Cohort dates. Current-period fulfillment may come from older cohorts. |
| Sales growth | (Current posted value − prior bucket value) ÷ prior bucket value | Adjacent buckets of the same currency and unit. A missing or zero prior value yields null. |
| Sales rankings | Descending and ascending posted value ranks for rows with observed posted value | Product, currency, unit. Product ID breaks ties deterministically. |
| Purchase receipt value | Sum receipt quantity × confirmed unit purchase price, rounded per line | Posted receipt date, per currency. |
| Purchase price trend | Posted receipt value ÷ receipt quantity | Receipt date by product, supplier, warehouse, currency and unit. |
| Ordered and received quantity | Confirmed purchase-line quantity and posted receipt quantity | Confirmation and receipt dates, respectively. Cancelled orders are excluded from the ordered cohort. |
| Purchase completion | Completed eligible lines ÷ eligible lines, or fully completed selected orders ÷ selected eligible orders | Cohort as of report end. Product filtering restricts included lines. |
| Purchase outstanding | Sum ordered less posted quantity for open lines only | Summary includes all open confirmation cohorts as of report end. Trends use the selected confirmation buckets. Closed and cancelled remaining quantities appear separately. |
| Supplier fill | Posted-to-date quantity ÷ ordered quantity for confirmed non-cancelled lines | Confirmation cohort by supplier, product, unit and currency. Supplier report requires minimum samples. |
| Supplier lead time | Receipt business date minus confirmation date, summarized by mean, median and population deviation | Posted receipt lines with both dates. Minimum sample applies. |
| On time and delayed delivery | Receipt lines with delay ≤ 0 or > 0 ÷ receipt lines with an expected date | Receipt business date. Supplier rank uses on-time rate within each product, unit and currency. |
| Partial delivery frequency | Confirmation lines still partially received or received through multiple postings ÷ qualifying lines | Cohort as of report end, minimum sample applies. |
| Physical, eligible and blocked stock | Reconciled physical and captured eligible quantities. Blocked is physical minus eligible. | Latest published snapshot at or before report end. A total with incomplete eligibility remains unavailable. |
| Low and excess stock | Physical at or below active reorder point, or above configured maximum | Latest operational snapshot with applicable policies. |
| Stockout frequency | Zero physical stock days ÷ observed stock snapshots | Product, warehouse, and unit. Absent snapshots are unavailable. |
| Daily demand and coverage | Mean confirmed demand over observed daily rows. Coverage is physical stock ÷ mean demand. | Demand knowledge comes from DEV-018. Unknown days are excluded from the mean. |
| Quantity turnover proxy | Posted fulfilled quantity ÷ mean observed physical stock | Period per product, warehouse and unit. |
| Expiry exposure | Positive physical stock grouped by captured expiry classification | Days remaining measure expiry date minus snapshot date. Zero days is critical. Missing historical classification remains unavailable. Estimated cost requires reliable remaining-layer cost and is unavailable in the current contract. |
| Stock movements | Count ledger lines and distinct transaction IDs within the reported grouping, plus signed net quantity | Movement business date. Adjustment frequency is adjustment lines ÷ movement lines. Transfer conservation checks both warehouse sides by transaction, product and unit. |
| Warehouse occupancy | Distinct occupied active bins ÷ active bins | Current published storage and balance projections. Occupied bin count also includes occupied inactive bins. Historical occupancy is unavailable. |
| Inventory inactivity | Consecutive observed zero-confirmed-demand days ending at the snapshot | Physical stock must be positive. Missing days interrupt the streak. The classification identifies new, blocked, unavailable and insufficient-history stock separately. |

KPI coverage and stockouts retain product and warehouse grain. Warehouse figures group related quantities by unit. Captured expiry policies come from DEV-018's product and global policy evaluation. Revenue accounting, realized losses, and financial turnover are outside the metric definitions.
