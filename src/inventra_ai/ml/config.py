"""Server-controlled configuration for training and inference."""

import os
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Source = Literal["SYNTHETIC", "OPERATIONAL"]
Family = Literal["demand", "expiry-risk", "supplier-delay", "anomaly"]


class MLConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    source: Source | None = None
    family: Family | None = None
    dataset_version: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    forecast_horizon: Literal[1] = 1
    min_train_rows: int = Field(default=50, ge=2)
    min_class_rows: int = Field(default=5, ge=2)
    cv_folds: int = Field(default=3, ge=2, le=10)
    trials: int = Field(default=10, ge=0, le=50)
    timeout_seconds: int = Field(default=120, ge=1, le=3600)
    threads: int = Field(default=1, ge=1, le=8)
    max_dataset_rows: int = Field(default=200_000, ge=2, le=1_000_000)
    max_batch_rows: int = Field(default=100, ge=1, le=1000)
    min_drift_rows: int = Field(default=50, ge=10)
    psi_threshold: float = Field(default=0.25, gt=0)
    ks_threshold: float = Field(default=0.2, gt=0, le=1)
    classification_threshold: float = Field(default=0.5, gt=0, lt=1)
    contamination: float = Field(default=0.05, gt=0, le=0.5)
    max_publication_age_days: int = Field(default=2, ge=1, le=365)
    operational_max_demand_wape: float | None = Field(default=None, gt=0)
    operational_max_supplier_mae: float | None = Field(default=None, gt=0)
    operational_min_expiry_pr_auc: float | None = Field(default=None, gt=0, le=1)
    dataset_root: Path = Path("data")
    model_root: Path = Path("artifacts/models")
    tracking_root: Path = Path("artifacts/experiments")


def read_config() -> MLConfig:
    if path := os.environ.get("INVENTRA_ML_CONFIG"):
        with Path(path).open("rb") as stream:
            return MLConfig.model_validate(tomllib.load(stream))
    return MLConfig()
