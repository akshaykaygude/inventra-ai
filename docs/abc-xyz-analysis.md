# ABC-XYZ segmentation

ABC sorts gross dispatched sales or purchase receipt value descending independently for each currency. Defaults are 80% and 95% cumulative value. A value block is assigned using the cumulative share before the block. Equal values share rank and class, and the displayed cumulative contribution includes the entire block. Observed zero value is C when the currency has positive total value. Missing activity/value and zero-total currencies carry explicit reasons.

XYZ calculates population standard deviation divided by mean confirmed daily demand. It uses observed days with all represented warehouse scopes available for the product and unit. Missing days are excluded and observed zeroes remain zero. At least seven observed days are required by default. X is at or below 0.5, Y is above 0.5 through 1.0, and Z is above 1.0. Zero-mean series remain unclassified.

The matrix combines classes by product, preserving currency and quantity-unit variants. Suggestions are descriptive and rule-based. Inactivity screening separately counts a contiguous observed zero-demand streak ending on the physical snapshot. The default thresholds are 30 and 90 days. Select a sufficiently long period. Dedicated inactivity endpoints use the dead-stock threshold as a minimum default window when no explicit start is supplied.
