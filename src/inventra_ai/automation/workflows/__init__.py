"""Allowlisted workflow definitions."""

from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from inventra_ai.ml.inference.service import Subject


class RunInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(pattern=r"^(operational|synthetic)$")
    product_id: UUID | None = None
    warehouse_id: UUID | None = None
    subjects: list[Subject] = Field(default_factory=list, max_length=100)
    execution_id: str | None = Field(default=None, max_length=128)


class RunOutput(BaseModel):
    summary: dict
    availability: str = "available"


@dataclass(frozen=True)
class Workflow:
    identifier: str
    name: str
    schedule: str
    version: int = 1
    allowed_triggers: tuple[str, ...] = ("manual", "scheduled", "webhook")
    source_scopes: tuple[str, ...] = ("operational", "synthetic")

    @property
    def permission(self) -> str:
        return f"automation:{self.identifier}:run"


WORKFLOWS = {
    workflow.identifier: workflow
    for workflow in (
        Workflow("WF-001", "Low-stock monitoring", "0 * * * *"),
        Workflow("WF-002", "Expiry monitoring", "0 8 * * *"),
        Workflow("WF-003", "Replenishment recommendations", "30 8 * * *"),
        Workflow("WF-004", "Supplier delay monitoring", "0 9 * * *"),
        Workflow("WF-005", "Inventory anomaly review", "0 */4 * * *"),
        Workflow("WF-006", "Data engineering pipeline", "0 5 * * *"),
        Workflow("WF-007", "Demand forecasting", "0 6 * * *"),
        Workflow("WF-008", "Executive business report", "30 9 * * *"),
        Workflow("WF-009", "Model drift monitoring", "0 7 * * 1"),
        Workflow("WF-010", "Pending approval reminders", "0 * * * *"),
    )
}
