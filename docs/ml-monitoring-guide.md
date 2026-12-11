# Monitoring and drift

Run `python -m inventra_ai.ml.cli monitor --source SYNTHETIC <model-id>` after publishing features or making predictions. Admin endpoints serve saved monitoring results.

Monitoring records integrity, publication age, sampled prediction volume, failures and mean latency. The drift report compares a bounded eligible training reference against recent eligible rows from the latest source-compatible publication. Numeric drift uses PSI with training quantile bins and a 0.5 count adjustment, plus the two-sample Kolmogorov-Smirnov statistic. Categorical drift uses total variation distance. The defaults are 50 observations per sample, PSI of 0.25 and KS or total variation of 0.2.

Outcome-based metrics require sufficient matching verified outcome records. Monitoring can report availability before there are enough observations for metrics. Changes in feature or score distributions indicate a shift in the sampled data. Performance requires actual outcomes, and monitoring leaves retraining and activation to explicit operator actions.
