# Feature engineering

Feature columns and their physical types are listed in each dataset manifest. Use those allowlists when selecting model inputs.

| Feature family | Inputs and calculation |
| --- | --- |
| Calendar | Observation date gives weekday, month and weekend. Movement hour uses UTC. |
| Demand lags and statistics | Earlier confirmed demand for the same product, warehouse and unit. Lags are 1, 7, 14 and 28 days. Means use 7, 14 and 30 days, population deviations use 7 and 30, and extrema use 7. Full windows are required. |
| Prior stock | Previous day's reconciled physical quantity. The zero-stock flag remains missing if prior stock is unavailable. |
| Batch age and shelf life | Snapshot date, manufacture date and known expiry date give age, days remaining and the remaining-to-total-life ratio. |
| Sales velocity and stockout frequency | Prior observations of fulfilled quantity and zero physical stock within product, warehouse and unit, using the last 30 rows of the respective series. |
| Expiry exposure | Prior classified expiry observations within batch, warehouse and product unit. |
| Stock coverage and turnover | Eligible stock divided by historical sales velocity, and historical sales velocity divided by physical stock, respectively. Zero denominators yield null. |
| Supplier history | Prior completed lines for the supplier, product and unit provide quantity-weighted fill, mean lead time and late-delivery frequency where dates are known. |
| Movement history | Previous movements within product, warehouse and unit provide mean, population deviation, count and fraction of adjustments. Tied timestamps are excluded from one another's history. |

The dataset catalog describes prediction times and target semantics. Features preserve missing observations. The pipeline performs no scaling, encoding, or imputation fit.
