"""Deterministic tensor sample datasets and bounded DataLoaders."""

import torch
from torch.utils.data import DataLoader, TensorDataset


def loader(inputs, targets, config, *, train=False):
    samples = TensorDataset(torch.from_numpy(inputs), torch.from_numpy(targets))
    return DataLoader(
        samples,
        batch_size=config.batch_size,
        shuffle=train,
        num_workers=config.workers,
        generator=torch.Generator().manual_seed(config.seed),
        drop_last=False,
    )
