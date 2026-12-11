"""Allowlisted neural architecture factory."""

from typing import Literal

import torch
from pydantic import BaseModel, ConfigDict, Field
from torch import nn

Architecture = Literal[
    "lstm", "gru", "cnn", "expiry-ann", "supplier-ann", "autoencoder"
]
FAMILIES = {
    "lstm": "demand",
    "gru": "demand",
    "cnn": "demand",
    "expiry-ann": "expiry-risk",
    "supplier-ann": "supplier-delay",
    "autoencoder": "anomaly",
}


class NetworkSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    architecture: Architecture
    inputs: int = Field(ge=1, le=512)
    hidden: int = Field(ge=4, le=256)
    layers: int = Field(ge=1, le=4)
    dropout: float = Field(ge=0, lt=0.8)
    length: int = Field(ge=7, le=90)
    kernel: Literal[3, 5, 7]
    latent: int = Field(ge=1, le=64)


class Network(nn.Module):
    def __init__(self, spec: NetworkSpec):
        super().__init__()
        self.spec = spec
        kind = spec.architecture
        self.sequence = FAMILIES[kind] == "demand"
        if kind in {"lstm", "gru"}:
            cls = nn.LSTM if kind == "lstm" else nn.GRU
            self.encoder = cls(
                spec.inputs,
                spec.hidden,
                spec.layers,
                batch_first=True,
                dropout=spec.dropout if spec.layers > 1 else 0.0,
            )
        elif kind == "cnn":
            modules = []
            width = spec.inputs
            for _ in range(spec.layers):
                modules.extend(
                    (
                        nn.Conv1d(
                            width, spec.hidden, spec.kernel, padding=spec.kernel // 2
                        ),
                        nn.ReLU(),
                        nn.Dropout(spec.dropout),
                    )
                )
                width = spec.hidden
            self.encoder = nn.Sequential(*modules)
        else:
            modules = []
            width = spec.inputs
            for _ in range(spec.layers):
                modules.extend(
                    (nn.Linear(width, spec.hidden), nn.ReLU(), nn.Dropout(spec.dropout))
                )
                width = spec.hidden
            self.encoder = nn.Sequential(*modules)
        self.head = (
            nn.Sequential(
                nn.Linear(spec.hidden, spec.latent),
                nn.ReLU(),
                nn.Linear(spec.latent, spec.hidden),
                nn.ReLU(),
                nn.Linear(spec.hidden, spec.inputs),
            )
            if kind == "autoencoder"
            else nn.Sequential(nn.Dropout(spec.dropout), nn.Linear(spec.hidden, 1))
        )

    def forward(self, values):
        spec = self.spec
        shape = (spec.length, spec.inputs) if self.sequence else (spec.inputs,)
        if tuple(values.shape[1:]) != shape:
            raise ValueError("Invalid neural input dimensions")
        if spec.architecture in {"lstm", "gru"}:
            encoded = self.encoder(values)[0][:, -1, :]
        elif spec.architecture == "cnn":
            encoded = self.encoder(values.transpose(1, 2)).mean(dim=2)
        else:
            encoded = self.encoder(values)
        output = self.head(encoded)
        if self.sequence:
            return torch.nn.functional.softplus(output[:, 0])
        return output if spec.architecture == "autoencoder" else output[:, 0]
