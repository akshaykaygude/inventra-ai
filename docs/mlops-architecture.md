# MLOps architecture
```mermaid
flowchart LR
  Fixture --> Pipeline
  ApprovedSource --> Pipeline
  Pipeline --> Quality --> Parquet
  Parquet --> Training
  Parquet --> Manifest --> Registry
  Training --> MLflow
  Training --> Artifacts --> Registry
  Registry --> Review --> Admin --> Activation --> Prediction
  Prediction --> Monitoring --> Proposal --> Review
```
Keep separate publication roots under data/features by source. The registry binds
immutable UUID model directories under artifacts/models to source, family and
training run. Preserve this layout for compatibility. Use distinct environments,
storage and database credentials for operational and fictional work. Only the
trainer receives a writable model mount. Rebuild the original dependency
environment before loading trusted artifacts.

Explicit fictional pipeline commands, run in a separate disposable environment
with the project installed including ml, ml-training and dl extras, are below.
Full publication performs transformations, quality checks and chronological feature
splits. Inspect quality and eligibility before continuing. Small fixtures can be
ineligible for training.

```sh
python -m inventra_ai.data_engineering.cli synthetic --profile fixture
python -m inventra_ai.data_engineering.cli full --source synthetic --profile fixture
python -m inventra_ai.data_engineering.cli datasets
python -m inventra_ai.ml.cli validate --source SYNTHETIC
python -m inventra_ai.ml.cli train --source SYNTHETIC
python -m inventra_ai.ml.cli evaluate --source SYNTHETIC
python -m inventra_ai.deep_learning.cli validate --source SYNTHETIC
python -m inventra_ai.deep_learning.cli sequences --source SYNTHETIC
python -m inventra_ai.deep_learning.cli train --source SYNTHETIC --architecture all
python -m inventra_ai.deep_learning.cli evaluate --source SYNTHETIC
```

Use [DVC](dvc-guide.md), [tracking](mlflow-guide.md) and
[activation review](model-deployment-guide.md) independently. Startup never trains.
