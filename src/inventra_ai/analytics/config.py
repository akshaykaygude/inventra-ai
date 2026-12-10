"""Bounds and classification settings for reporting."""

from decimal import Decimal
from os import getenv
from pathlib import Path
from tomllib import load
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AnalyticsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    default_days: int = Field(30, ge=1)
    max_days: int = Field(366, ge=1, le=3660)
    business_timezone: str = "Asia/Kolkata"
    abc_a: Decimal = Field(Decimal(".80"), gt=0, lt=1)
    abc_b: Decimal = Field(Decimal(".95"), gt=0, lt=1)
    xyz_x: float = Field(0.5, gt=0, allow_inf_nan=False)
    xyz_y: float = Field(1, gt=0, allow_inf_nan=False)
    slow_days: int = Field(30, ge=1)
    dead_days: int = Field(90, ge=2)
    min_samples: int = Field(7, ge=2, le=3660)
    max_export_rows: int = Field(10000, ge=1, le=50000)
    max_chart_points: int = Field(500, ge=1, le=5000)
    freshness_days: int = Field(2, ge=0, le=365)
    query_timeout_ms: int = Field(10000, ge=100, le=120000)
    max_analysis_rows: int = Field(100000, ge=1, le=1000000)
    artifact_root: Path = Path("data")

    @model_validator(mode="after")
    def ordered_thresholds(self):
        if not (self.abc_a < self.abc_b and self.xyz_x < self.xyz_y):
            raise ValueError("Classification thresholds must increase")
        if self.default_days > self.max_days or self.slow_days >= self.dead_days:
            raise ValueError("Reporting or inactivity thresholds are out of order")
        try:
            ZoneInfo(self.business_timezone)
        except (KeyError, ValueError):
            raise ValueError("Use an IANA business timezone") from None
        return self


def read_config(timezone: str, path: Path | None = None) -> AnalyticsConfig:
    configured = getenv("INVENTRA_ANALYTICS_CONFIG")
    path = path or (Path(configured) if configured else None)
    options = {"business_timezone": timezone}
    if path is not None:
        with path.open("rb") as stream:
            options.update(load(stream))
    return AnalyticsConfig.model_validate(options)
