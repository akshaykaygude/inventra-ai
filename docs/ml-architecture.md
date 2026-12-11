# Predictive intelligence architecture

```mermaid
flowchart LR
    A[DEV-018 source-scoped publication] --> B[Registered Parquet and manifests]
    B --> C[Temporal training CLI]
    C --> D[Local MLflow]
    C --> E[Immutable model artifacts]
    C --> F[PostgreSQL ML registry]
    G[Active Admin JWT] --> H[FastAPI inference and deployment]
    B --> H
    E --> H
    F --> H
    H --> I[Prediction history]
    I --> J[Monitoring CLI]
    B --> J
    J --> F
```

The dataset loader checks source identity, manifest and Parquet integrity and a fixed feature contract. Fitted transforms travel with the estimator. Inference resolves identifiers against approved publication rows. For one-day demand following the last observed date, inference runs the same lag and rolling functions on approved historical demand. Demand uses lag, rolling and calendar features at both training and serving time.

Use separate writable storage for the training process and read-only access to model artifacts for the serving identity. Model artifacts and the registry together define the trust boundary. Install the same estimator-library versions in training and serving.
