# Local TensorBoard

Each final architecture logs a separate event stream under its training run UUID. Logs include train and validation loss, validation objective, learning rate, epoch duration and parameter count. Use the configured tensorboard root.

```powershell
tensorboard --logdir artifacts/tensorboard --host 127.0.0.1
```

The HTTP API omits local TensorBoard directories. MLflow records the dataset version, architecture, epoch history, fitted settings, evaluation, checkpoint digest and relative TensorBoard run reference. The application registry governs serving eligibility.
