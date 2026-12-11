"""Validated local training parameters."""

import os
import tomllib
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DLConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    seed: int = Field(42, ge=0, le=2**32 - 1)
    device: Literal["cpu", "cuda"] = "cpu"
    sequence_length: int = Field(28, ge=7, le=90)
    batch_size: int = Field(32, ge=1, le=512)
    hidden_size: int = Field(64, ge=4, le=256)
    layers: int = Field(1, ge=1, le=4)
    dropout: float = Field(0.2, ge=0, lt=0.8)
    learning_rate: float = Field(0.001, gt=0, le=0.1)
    weight_decay: float = Field(0.0001, ge=0, le=1)
    epochs: int = Field(50, ge=1, le=200)
    patience: int = Field(5, ge=1, le=50)
    gradient_clip: float = Field(1, gt=0, le=100)
    trials: int = Field(5, ge=0, le=20)
    timeout_seconds: int = Field(300, ge=1, le=3600)
    threads: int = Field(1, ge=1, le=8)
    workers: int = Field(0, ge=0, le=2)
    min_samples: int = Field(50, ge=4)
    min_class_rows: int = Field(5, ge=2)
    max_tensor_values: int = Field(10_000_000, ge=1000, le=40_000_000)
    kernel_size: Literal[3, 5, 7] = 3
    latent_size: int = Field(8, ge=1, le=64)
    optimizer: Literal["adam", "adamw"] = "adamw"
    regression_loss: Literal["mse", "l1", "huber"] = "huber"
    tensorboard_root: Path = Path("artifacts/tensorboard")
    previously_observed_through: date | None = None


def read_config():
    if path := os.environ.get("INVENTRA_DL_CONFIG"):
        with Path(path).open("rb") as stream:
            return DLConfig.model_validate(tomllib.load(stream))
    return DLConfig()
