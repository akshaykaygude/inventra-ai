"""Server-owned configuration for advisory workflows."""

import os
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AgentName = Literal[
    "inventory",
    "expiry",
    "forecasting",
    "procurement",
    "supplier",
    "anomaly",
    "analytics",
    "knowledge",
]
AGENTS: tuple[AgentName, ...] = (
    "inventory",
    "expiry",
    "forecasting",
    "procurement",
    "supplier",
    "anomaly",
    "analytics",
    "knowledge",
)


class AgentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["deterministic", "llm_assisted"] = "deterministic"
    enabled_agents: frozenset[AgentName] = frozenset(AGENTS)
    graph_steps: int = Field(20, ge=10, le=100)
    tool_calls: int = Field(12, ge=1, le=64)
    duration_seconds: int = Field(120, ge=1, le=300)
    tool_timeout_seconds: int = Field(15, ge=1, le=60)
    retries: int = Field(2, ge=0, le=2)
    parallel_tasks: int = Field(3, ge=1, le=8)
    context_tokens: int = Field(4000, ge=256, le=24000)
    output_tokens: int = Field(400, ge=100, le=2000)
    conversation_history: int = Field(4, ge=0, le=16)
    checkpoint_days: int = Field(7, ge=1, le=90)
    approval_hours: int = Field(24, ge=1, le=168)
    requests_per_minute: int = Field(10, ge=1, le=60)
    response_bytes: int = Field(12000, ge=1024, le=12000)
    allow_external: bool = False
    supplier_min_receipts: int = Field(3, ge=1, le=1000)
    supplier_delivery_weight: float = Field(0.5, ge=0, le=1)
    supplier_lead_weight: float = Field(0.2, ge=0, le=1)

    @model_validator(mode="after")
    def weights(self):
        if self.supplier_delivery_weight + self.supplier_lead_weight > 1:
            raise ValueError("Supplier weights must leave a nonnegative price weight")
        return self


@lru_cache(maxsize=4)
def read_config(path: str | None = None) -> AgentConfig:
    if path:
        with Path(path).open("rb") as stream:
            return AgentConfig.model_validate(tomllib.load(stream))
    return AgentConfig()


def settings() -> AgentConfig:
    return read_config(os.environ.get("INVENTRA_AGENTS_CONFIG"))
