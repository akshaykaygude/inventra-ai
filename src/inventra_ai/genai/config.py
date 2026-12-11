"""Server-controlled configuration with default-denied external transmission."""

import os
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator


class GenAIConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: Literal["disabled", "demo", "openai", "local"] = "disabled"
    embedding_provider: Literal["demo", "openai", "local"] = "demo"
    demo_enabled: bool = False
    model: str = ""
    local_model: Path | None = None
    local_embedding: Path | None = None
    local_reranker: Path | None = None
    device: Literal["cpu", "cuda"] = "cpu"
    embedding_model: str = "hash-terms-v1"
    embedding_revision: str = "v1"
    dimension: int = Field(384, ge=16, le=3072)
    api_key: SecretStr | None = Field(default=None, exclude=True)
    allow_external: bool = False
    allow_operational_external: bool = False
    temperature: float = Field(0, ge=0, le=1)
    output_tokens: int = Field(400, ge=100, le=2000)
    context_tokens: int = Field(6000, ge=500, le=24000)
    timeout: float = Field(15, ge=1, le=60)
    retries: int = Field(0, ge=0, le=2)
    regenerate_once: bool = False
    chunk_tokens: int = Field(500, ge=80, le=1000)
    overlap_tokens: int = Field(75, ge=0, le=200)
    top_k: int = Field(5, ge=1, le=20)
    rerank: Literal["none", "overlap", "cross-encoder"] = "overlap"
    candidates: int = Field(20, ge=1, le=50)
    min_similarity: float = Field(0.25, ge=0, le=1)
    max_document_bytes: int = Field(4_194_304, ge=1024, le=16_777_216)
    max_pages: int = Field(60, ge=1, le=200)
    max_chunks: int = Field(160, ge=1, le=500)
    max_kb_chunks: int = Field(5000, ge=100, le=10000)
    history_messages: int = Field(6, ge=0, le=16)
    threads: int = Field(1, ge=1, le=4)
    per_minute: int = Field(20, ge=1, le=120)
    max_request_usd: float = Field(0, ge=0, le=10)
    input_usd_per_million: float | None = Field(None, gt=0, le=2000)
    output_usd_per_million: float | None = Field(None, gt=0, le=5000)
    embedding_usd_per_million: float | None = Field(None, gt=0, le=2000)

    @model_validator(mode="after")
    def bounds(self):
        if self.overlap_tokens >= self.chunk_tokens or self.top_k > self.candidates:
            raise ValueError("Invalid chunk overlap or retrieval bounds")
        return self


@lru_cache(maxsize=4)
def read_config(path=None):
    data = {}
    if path:
        with Path(path).open("rb") as stream:
            data = tomllib.load(stream)
    if secret := os.environ.get("INVENTRA_GENAI_OPENAI_API_KEY"):
        data["api_key"] = secret
    return GenAIConfig.model_validate(data)


def settings():
    return read_config(os.environ.get("INVENTRA_GENAI_CONFIG"))
