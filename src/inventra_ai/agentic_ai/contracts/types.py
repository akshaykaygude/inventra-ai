"""Typed inputs and results shared across the Supervisor and specialists."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field

from inventra_ai.agentic_ai.config import AgentName
from inventra_ai.genai.contracts.types import Chat, Payload
from inventra_ai.ml.inference.service import Subject

Workflow = Literal[
    "auto",
    "inventory_review",
    "expiry_mitigation",
    "demand_forecast",
    "replenishment",
    "supplier_selection",
    "anomaly_investigation",
    "analytics_review",
    "knowledge_question",
    "daily_review",
    "multi_domain",
]


class PredictionSubjects(Payload):
    demand: Subject | None = None
    expiry_risk: Subject | None = None
    supplier_delay: Subject | None = None
    anomaly: Subject | None = None


class RunRequest(Chat):
    workflow: Workflow = "auto"
    subjects: PredictionSubjects = Field(default_factory=PredictionSubjects)
    warehouse_id: UUID | None = None
    allocation_quantity: Decimal | None = Field(
        None, gt=0, max_digits=18, decimal_places=3
    )


class Task(Payload):
    id: str = Field(pattern=r"^[a-z][a-z_]{0,39}$")
    agent: AgentName
    objective: str = Field(min_length=1, max_length=120)
    tools: tuple[str, ...] = Field(min_length=1, max_length=12)
    dependencies: tuple[str, ...] = ()
    expected_output: Literal["evidence"] = "evidence"
    status: Literal["pending", "complete", "partial"] = "pending"
    budget: int = Field(ge=1, le=12)


class EvidenceReference(Payload):
    id: UUID
    tool: str
    kind: Literal["business", "analytics", "document", "prediction"]
    source_type: Literal["OPERATIONAL", "SYNTHETIC"]
    provenance: dict


class ToolResult(Payload):
    tool: str
    attempt_count: int = Field(ge=0)
    duration_ms: int = Field(ge=0)
    evidence: list[EvidenceReference] = Field(default_factory=list)
    error: str | None = None
