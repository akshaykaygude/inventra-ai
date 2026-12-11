"""Bounded neural contributions against a zero-normalized reference."""

import numpy as np
import torch

from inventra_ai.deep_learning.preprocessing.tensors import tabular_names


def explain(pipeline, contract, values, limit=16):
    model = pipeline.model.eval()
    inputs = torch.from_numpy(values[:limit])
    if model.spec.architecture == "autoencoder":
        with torch.inference_mode():
            effect = (model(inputs) - inputs).square().numpy()
        method = "feature_reconstruction_error"
    else:
        try:
            from captum.attr import IntegratedGradients
        except ImportError:
            return {"status": "unavailable", "reason": "Captum is unavailable"}
        effect = (
            IntegratedGradients(model)
            .attribute(
                inputs,
                baselines=torch.zeros_like(inputs),
                n_steps=16,
                internal_batch_size=32,
            )
            .detach()
            .numpy()
        )
        method = "integrated_gradients"
    if not np.isfinite(effect).all():
        return {"status": "unavailable", "reason": "Non-finite feature contributions"}
    if model.sequence:
        effect = effect[:, :, 0]
        names = [f"day_{i - model.spec.length}" for i in range(model.spec.length)]
    else:
        names = tabular_names(contract, pipeline.preprocessing)
    aggregate = effect[0] if len(inputs) == 1 else np.abs(effect).mean(axis=0)
    order = np.argsort(np.abs(aggregate))[-12:][::-1]
    return {
        "status": "available",
        "method": method,
        "samples": len(inputs),
        "features": [
            {"feature": names[i], "contribution": float(aggregate[i])} for i in order
        ],
    }
