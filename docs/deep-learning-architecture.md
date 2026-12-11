# Deep learning architecture

```mermaid
flowchart LR
    A[DEV-018 verified publication] --> B[Matched chronological cohorts]
    B --> C[Training-only tensor transforms]
    C --> D[PyTorch training and validation]
    D --> E[TensorBoard and MLflow]
    D --> F[Verified state dictionary]
    F --> G[DEV-020 model registry]
    G --> H[Unified active-Admin inference]
    H --> I[Shared history and monitoring]
```

The fitting loop moves a batch to the configured device, clears gradients, calls the network, computes loss, backpropagates, clips gradients and updates weights. Evaluation runs in inference mode. Validation controls early stopping and the selected weights are restored before test scoring.

Each registered UUID contains one checkpoint. The shared registry stores the framework, architecture, feature contract, fitted transform and immutable digest. The application uses the existing seven registry tables and existing deployment lock. No new database migration is required. CPU inference uses an allowlisted architecture and loads checkpoint contents with `weights_only=True`.
