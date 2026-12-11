# Deep learning training

Install CPU PyTorch before installing the project groups.

```powershell
python -m pip install "torch>=2.6,<3" --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e ".[dev,ml,ml-training,dl]"
python -m inventra_ai.deep_learning.cli validate --source SYNTHETIC
python -m inventra_ai.deep_learning.cli sequences --source SYNTHETIC
python -m inventra_ai.deep_learning.cli train --source SYNTHETIC --architecture all
python -m inventra_ai.deep_learning.cli tune --source SYNTHETIC --architecture lstm
python -m inventra_ai.deep_learning.cli evaluate --source SYNTHETIC
python -m inventra_ai.deep_learning.cli compare --source SYNTHETIC
python -m inventra_ai.deep_learning.cli models --source SYNTHETIC
python -m inventra_ai.deep_learning.cli monitor --source SYNTHETIC <model-id>
```

Use `INVENTRA_ML_CONFIG` for the registered DEV-018 dataset root, model root and local MLflow root. Use `INVENTRA_DL_CONFIG` for training and TensorBoard settings. The example config uses 28 days, CPU, 50 epochs and five trials. The CI profile uses smaller limits. The training seed and actual device are recorded. Hardware and library changes can affect reproducibility.

Optuna uses expanding folds with target-window purging and independently fitted transforms. Batches are shuffled only within training. Training checks the time budget between batches. CUDA requires explicit configuration and a compatible local installation. Inference runs on CPU.
