# Prediction API

All endpoints are under `/api/v1/ml` and require an active Admin bearer token. Use `source_type=SYNTHETIC` or `source_type=OPERATIONAL` on reads and deployment actions. Prediction requests carry source in the body.

| Operation | Routes |
| --- | --- |
| Registry | `GET /summary`, `GET /models`, `GET /models/{id}`, `GET /models/{id}/metrics`, `GET /models/{id}/importance`, `GET /models/{id}/versions` |
| Deployment | `POST /models/{id}/activate`, `POST /models/{id}/retire` |
| Training history | `GET /training-runs`, `GET /training-runs/{id}`, `GET /model-comparison` |
| Predict | `POST /predict/demand`, `POST /predict/expiry-risk`, `POST /predict/supplier-delay`, `POST /predict/anomaly`, `POST /predict/batch` |
| Prediction history | `GET /predictions`, `GET /predictions/{id}`, `GET /prediction-runs`, `GET /prediction-runs/{id}` |
| Monitoring | `GET /monitoring/summary`, `GET /monitoring/drift`, `GET /monitoring/performance` |

Send `subject` with an ISO business date and family identifiers. Demand uses product and warehouse IDs, with unit when needed, and supports horizon 1. The subject date is the forecast date. Expiry uses product, warehouse and batch IDs and the snapshot date. Supplier delay uses supplier, product and purchase order item IDs and the confirmation date. Anomaly uses the movement ID as `id` and its observation date.

A batch body replaces `subject` with `subjects` and adds `family`. An optional `model_id` selects the active version explicitly. Unavailable whole requests return HTTP 409. Per-record unavailability is included in the persisted result and failure count. List endpoints accept bounded `page` and `page_size`. The fingerprint identifies the request, model and selected feature publication.

Demand returns predicted quantity without an interval. Expiry returns an advisory score and days until expiry. Supplier risk returns signed predicted delay. Anomaly returns a score and review flag. Operational policy continues to govern all inventory actions.
