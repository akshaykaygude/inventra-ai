# Deep learning APIs

Supply an active Admin bearer token and an explicit source on each request. Under `/api/v1/deep-learning`, GET routes include `/summary`, `/architectures`, `/models`, `/models/{id}`, `/models/{id}/training-history`, `/models/{id}/explainability`, `/model-comparison` and `/monitoring`. List responses support bounded pagination.

Activate synthetic models through the shared ML deployment endpoint. Use the existing ML prediction, batch and history endpoints for either framework. Neural demand requires complete observation history and returns explicit unavailability when a sequence is missing.

Single neural requests can include Integrated Gradients using a zero-normalized reference. Demand contributions identify historical time steps. Autoencoder contributions show feature-level squared error. Training summaries average absolute contributions over at most 16 training samples. Contributions describe model behavior.
