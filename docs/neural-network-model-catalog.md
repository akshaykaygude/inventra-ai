# Neural network model catalog

| Architecture | Input | Layers and output | Loss |
| --- | --- | --- | --- |
| LSTM | batch × days × 1 | LSTM, final hidden vector, dropout, dense, softplus | Huber by default |
| GRU | batch × days × 1 | GRU, final hidden vector, dropout, dense, softplus | Huber by default |
| CNN | batch × days × 1 | Transpose to channels-first, 1D convolution, ReLU, dropout, mean pooling, softplus head | Huber by default |
| Expiry ANN | batch × features | Dense, ReLU, dropout, one logit | Weighted BCE with logits |
| Supplier ANN | batch × features | Dense, ReLU, dropout, one signed output | Huber by default |
| Autoencoder | batch × features | Dense encoder, latent bottleneck, dense decoder, reconstructed features | Mean squared reconstruction error |

The expiry score applies a sigmoid at inference and remains uncalibrated. Huber reduces the influence of large residuals compared with MSE. Regression can also use MSE or L1. AdamW is the default optimizer and Adam is available. Dropout, weight decay, gradient clipping and early stopping limit overfitting and unstable updates.

The autoencoder reports mean squared feature reconstruction error. Where synthetic labels exist, known injected anomalies are excluded from the neural reference fit. Operational output alone provides no evidence about fraud.
