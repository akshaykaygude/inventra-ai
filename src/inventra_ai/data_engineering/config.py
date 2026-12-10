"""Validated configuration with separate read and explicit analytics write URLs."""

from pathlib import Path
from tomllib import load
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SourceType = Literal["OPERATIONAL", "SYNTHETIC"]
SCHEMA_VERSION = "1"


class PipelineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_size: int = Field(default=2000, ge=1, le=25000)
    max_rows: int = Field(default=1000000, ge=1, le=5000000)
    overlap_hours: int = Field(default=48, ge=1, le=720)
    coverage_warning_days: int = Field(default=30, ge=0)
    freshness_warning_days: int = Field(default=7, ge=0)
    artifact_root: Path = Path("data")
    train_fraction: float = Field(default=0.7, gt=0, lt=1)
    validation_fraction: float = Field(default=0.15, gt=0, lt=1)

    @model_validator(mode="after")
    def valid_split(self):
        if self.train_fraction + self.validation_fraction >= 1:
            raise ValueError("Split fractions must leave a test period")
        return self


def read_config(path: Path | None) -> PipelineConfig:
    if path is None:
        return PipelineConfig()
    with path.open("rb") as stream:
        return PipelineConfig.model_validate(load(stream))
