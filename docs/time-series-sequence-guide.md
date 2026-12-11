# Demand sequences

Each sequence covers the days immediately before a one-day forecast date. Group by product, warehouse and unit. Sort by business date. Require a contiguous observed calendar and preserve observed zero quantities. A missing observation makes the associated history unavailable. The target date is outside the input sequence.

An earlier partition can supply observed history for a later forecast origin. Normalization uses only training sequences. Tuning can shorten the configured window while comparison retains the cohort eligible for the configured maximum length. The serving path uses the same grain and continuity rules, including forecasts immediately after the last observation.
