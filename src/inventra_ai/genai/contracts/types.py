"""Request, evidence, and provider contracts."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from inventra_ai.ml.config import Source
from inventra_ai.ml.inference.service import Subject


class Unavailable(ValueError):
    """Sanitized application or provider failure."""


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Named(Payload):
    name: str = Field(min_length=1, max_length=120)


class Search(Payload):
    source_type: Source
    knowledge_base_id: UUID
    query: str = Field(min_length=1, max_length=1000)
    document_id: UUID | None = None
    top_k: int | None = Field(None, ge=1, le=20)


BusinessQuery = Literal[
    "dashboard",
    "sales/trends",
    "inventory/summary",
    "expiry/summary",
    "expiry/calendar",
    "procurement/summary",
    "suppliers/performance",
    "warehouses/performance",
    "segmentation/abc-xyz",
    "inventory/slow-moving",
    "stock-movements/summary",
    "product",
    "category",
    "warehouse",
    "supplier",
    "batch",
    "inventory-balances",
    "inventory-batches",
    "reorder-policies",
    "purchase-orders",
    "sales-orders",
    "demand",
    "expiry-risk",
    "supplier-delay",
    "anomaly",
]


class Chat(Payload):
    source_type: Source
    question: str = Field(min_length=1, max_length=1200)
    knowledge_base_id: UUID | None = None
    conversation_id: UUID | None = None
    report: BusinessQuery | None = None
    subject: Subject | None = None
    entity_id: UUID | None = None
    date_from: date | None = None
    date_to: date | None = None

    @model_validator(mode="after")
    def chronology(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("Invalid reporting period")
        return self


class Evidence(Payload):
    id: UUID
    kind: Literal["document", "business", "analytics", "prediction"]
    source_type: Source
    text: str
    metadata: dict = Field(default_factory=dict)


class Claim(Payload):
    evidence_id: UUID
    quotation: str = Field(min_length=1, max_length=1200)


class Generated(Payload):
    claims: list[Claim] = Field(max_length=6)


class Usage(Payload):
    input_tokens: int | None = Field(None, ge=0)
    output_tokens: int | None = Field(None, ge=0)
    estimated_usd: float | None = Field(None, ge=0)


class SearchResult(Payload):
    id: UUID
    items: list[Evidence]
    metrics: dict


class Answer(Payload):
    id: UUID
    conversation_id: UUID
    source_type: Source
    status: Literal[
        "answered", "abstained", "provider_unavailable", "citation_failed", "help"
    ]
    provider: str | None
    model: str | None
    answer: str
    citations: list[dict]
    structured: dict
    advisory: Literal[True]
    limitations: list[str]
    usage: Usage
    metrics: dict
