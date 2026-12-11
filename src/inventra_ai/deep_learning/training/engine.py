"""Bounded CPU or explicitly configured CUDA training."""

from time import monotonic

import numpy as np
import torch
from torch import nn

from inventra_ai.deep_learning.datasets.batches import loader
from inventra_ai.deep_learning.models.networks import Network, NetworkSpec
from inventra_ai.deep_learning.preprocessing.tensors import (
    finite,
    fit_tabular,
    sequences,
    tabular,
)
from inventra_ai.ml.datasets.load import Unavailable


def tensor_data(train, validation, dataset, family, history, config):
    contract = dataset.contract
    if family == "demand":
        left, right = [
            np.stack([history[i][-config.sequence_length :] for i in rows.index])
            for rows in (train, validation)
        ]
        state = {"mean": float(left.mean()), "scale": float(left.std()) or 1.0}
        return sequences(left, state), sequences(right, state), state
    state = fit_tabular(train, contract)
    return tabular(train, contract, state), tabular(validation, contract, state), state


def output(model, values, batch_size=256):
    model.eval()
    device = next(model.parameters()).device
    batches = torch.from_numpy(values).split(batch_size)
    with torch.inference_mode():
        results = []
        for batch in batches:
            batch = batch.to(device)
            result = model(batch)
            if model.spec.architecture == "autoencoder":
                result = (result - batch).square().mean(1)
            elif model.spec.architecture == "expiry-ann":
                result = result.sigmoid()
            results.append(result.cpu().numpy())
    return finite(np.concatenate(results))


def fit(
    dataset,
    family,
    architecture,
    train,
    validation,
    history,
    config,
    deadline,
    on_validation,
    writer=None,
):
    if monotonic() >= deadline:
        raise Unavailable("Training time budget exhausted")
    if config.device == "cuda" and not torch.cuda.is_available():
        raise Unavailable("Configured CUDA device is unavailable")
    torch.set_num_threads(config.threads)
    torch.manual_seed(config.seed)
    contract = dataset.contract
    if family == "anomaly" and dataset.registration["source_type"] == "SYNTHETIC":
        train = train.loc[train[contract.target].eq(False)]
    if len(train) < config.min_samples or validation.empty:
        raise Unavailable("Insufficient eligible chronological samples")
    if (len(train) + len(validation)) * (
        config.sequence_length
        if family == "demand"
        else 2 * len(contract.numeric) + 64 * len(contract.categorical)
    ) > config.max_tensor_values:
        raise Unavailable("Tensor preparation exceeds the configured memory budget")
    x, v, state = tensor_data(train, validation, dataset, family, history, config)
    if family == "anomaly":
        y, vy = x, v
        loss = nn.MSELoss()
    else:
        y, vy = [
            finite(rows[contract.target].astype(float).to_numpy())
            for rows in (train, validation)
        ]
        if family == "expiry-risk":
            for target in (y, vy):
                if not np.isin(target, [0, 1]).all():
                    raise Unavailable("Invalid binary expiry target")
                if (
                    min((target == 0).sum(), (target == 1).sum())
                    < config.min_class_rows
                ):
                    raise Unavailable("Insufficient expiry class diversity")
            loss = nn.BCEWithLogitsLoss(
                pos_weight=torch.tensor(
                    float((y == 0).sum() / (y == 1).sum()), device=config.device
                )
            )
        else:
            loss = {"mse": nn.MSELoss, "l1": nn.L1Loss, "huber": nn.HuberLoss}[
                config.regression_loss
            ]()
    spec = NetworkSpec(
        architecture=architecture,
        inputs=x.shape[-1],
        hidden=config.hidden_size,
        layers=config.layers,
        dropout=config.dropout,
        length=config.sequence_length,
        kernel=config.kernel_size,
        latent=config.latent_size,
    )
    model = Network(spec).to(config.device)
    optimizer_class = (
        torch.optim.AdamW if config.optimizer == "adamw" else torch.optim.Adam
    )
    optimizer = optimizer_class(
        model.parameters(), lr=config.learning_rate, weight_decay=config.weight_decay
    )
    left = loader(x, y, config, train=True)
    right = loader(v, vy, config)
    best, saved, epochs, best_epoch = float("inf"), None, [], 0
    parameter_count = sum(p.numel() for p in model.parameters())
    if writer:
        writer.add_scalar("model/parameters", parameter_count)
    for epoch in range(1, config.epochs + 1):
        start = monotonic()
        if start >= deadline:
            break
        model.train()
        total = 0.0
        for features, target in left:
            if monotonic() >= deadline:
                raise Unavailable(
                    "Training time budget exhausted during batch processing"
                )
            features, target = features.to(config.device), target.to(config.device)
            optimizer.zero_grad(set_to_none=True)
            error = loss(model(features), target)
            if not error.isfinite():
                raise Unavailable("Non-finite training loss")
            error.backward()
            try:
                nn.utils.clip_grad_norm_(
                    model.parameters(), config.gradient_clip, error_if_nonfinite=True
                )
            except RuntimeError:
                raise Unavailable("Non-finite gradients") from None
            optimizer.step()
            total += float(error.detach()) * len(features)
        model.eval()
        with torch.inference_mode():
            valid = sum(
                float(loss(model(batch.to(config.device)), target.to(config.device)))
                * len(batch)
                for batch, target in right
            ) / len(v)
        if not np.isfinite(valid):
            raise Unavailable("Non-finite validation loss")
        score = on_validation(output(model, v))
        if score is None:
            if family == "anomaly":
                score = valid
            else:
                raise Unavailable("Prespecified validation metric is undefined")
        row = {
            "epoch": epoch,
            "train_loss": total / len(x),
            "validation_loss": valid,
            "validation_objective": score,
            "learning_rate": config.learning_rate,
            "seconds": monotonic() - start,
        }
        epochs.append(row)
        if writer:
            for key, value in row.items():
                if key != "epoch":
                    writer.add_scalar(key, value, epoch)
        if score < best:
            best, best_epoch = score, epoch
            saved = {
                key: tensor.detach().cpu().clone()
                for key, tensor in model.state_dict().items()
            }
        elif epoch - best_epoch >= config.patience:
            break
    if saved is None:
        raise Unavailable("No usable validation checkpoint")
    model.load_state_dict(saved, strict=True)
    model.cpu().eval()
    return (
        model,
        state,
        {
            "epochs": epochs,
            "best_epoch": best_epoch,
            "parameters": parameter_count,
            "shape": list(x.shape[1:]),
        },
    )
