# Model catalog

| Family | Baselines | Candidates | Selection metric |
| --- | --- | --- | --- |
| Demand | Last demand, seven-day seasonal naive, seven-day moving average | Linear regression, random forest, XGBoost, LightGBM | Mean of defined WAPE across units |
| Expiry risk | Training prevalence and deterministic clearance/near-expiry rule | Logistic regression, random forest, XGBoost, LightGBM | Average precision |
| Supplier delay | Overall and supplier-specific historical median | Linear regression, random forest, XGBoost | MAE in days |
| Inventory anomaly | Historical movement IQR and deviation from prior scope mean | Isolation forest and novelty LOF | Average precision where synthetic labels contain both classes |

Demand predictions are clipped to zero and serve a one-day horizon. History must include lag 1, lag 7 and a complete prior seven-day mean. The expiry label tracks positive remaining stock after expiry, with censored snapshots excluded from supervised evaluation. The deterministic rule flags positive stock if estimated clearance exceeds days remaining or clearance is missing with seven days or fewer left. Expiry scores are uncalibrated. Supplier delay may be negative and requires known prior delay frequency and expected lead time.

Anomaly scores increase with abnormality. The threshold uses the upper training-score tail defined by contamination. Injected synthetic labels remain outside model inputs. Operational records without verified labels support distribution summaries. Flags request ledger review.

Global linear explanations report transformed coefficients. Supported tree models can report mean absolute SHAP values from up to 64 training rows. Local linear explanations report contributions in transformed feature space. Explanations describe fitted model responses. Unsupported explanations carry explicit unavailable status.
