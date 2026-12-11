# Model registry and deployment

The `ml` schema links training runs to DEV-018 dataset versions and model versions. Evaluations attach to model versions by partition. Deployment events record source and family, status, timestamps and Admin attribution. Prediction runs link a model version to an approved feature version. Immutable prediction records link to a run. Monitoring results attach to a model version.

```mermaid
stateDiagram-v2
    [*] --> CANDIDATE
    CANDIDATE --> VALIDATED
    CANDIDATE --> REJECTED
    VALIDATED --> ACTIVE: Admin activation
    VALIDATED --> REJECTED
    ACTIVE --> RETIRED
    RETIRED --> ACTIVE: Admin rollback
```

Activation holds a transaction lock for the family and source. A partial unique index permits one open active deployment. Select a previously validated, retired version to roll back. Models and datasets must share source and publication identity. Synthetic models serve synthetic requests only.

The training process creates each version in an immutable UUID directory and records the artifact digest. Inference reads registered UUID-derived paths, verifies the bytes and checks dependency and feature-contract compatibility before loading. Restrict writes to the trusted local training process. Joblib requires trusted provenance. The API accepts identifiers and has no model upload endpoint.
