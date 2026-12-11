"""Versioned source-scoped knowledge, conversation and evaluation tables."""

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB

from inventra_ai.db.base import Base


def column(name, kind=JSONB, *, nullable=False):
    return sa.Column(name, kind, nullable=nullable)


def link(name, target, *, nullable=False):
    return sa.Column(name, sa.Uuid, sa.ForeignKey(target + ".id"), nullable=nullable)


def table(name, *fields):
    return sa.Table(
        name,
        Base.metadata,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        *fields,
        schema="genai",
    )


def timestamp(name):
    return sa.Column(name, sa.DateTime(timezone=True))


def owner():
    return link("owner_id", "admins")


def source():
    return (
        column("source_type", sa.String(15)),
        sa.CheckConstraint(
            "source_type IN ('OPERATIONAL', 'SYNTHETIC')", name="valid_source"
        ),
    )


knowledge_bases = table(
    "knowledge_bases",
    owner(),
    *source(),
    column("name", sa.String(120)),
    timestamp("updated_at"),
    sa.UniqueConstraint("owner_id", "source_type", "name", name="uq_genai_kb"),
)
documents = table(
    "documents",
    link("knowledge_base_id", "genai.knowledge_bases"),
    column("title", sa.String(180)),
    column("format", sa.String(12)),
    timestamp("archived_at"),
    sa.UniqueConstraint("knowledge_base_id", "title", name="uq_genai_title"),
)
document_versions = table(
    "document_versions",
    link("document_id", "genai.documents"),
    column("version", sa.Integer),
    column("checksum", sa.String(64)),
    sa.UniqueConstraint("document_id", "version", name="uq_genai_version"),
    sa.UniqueConstraint("document_id", "checksum", name="uq_genai_checksum"),
)
document_chunks = table(
    "document_chunks",
    link("version_id", "genai.document_versions"),
    column("position", sa.Integer),
    column("body", sa.Text),
    column("page", sa.Integer, nullable=True),
    column("section", sa.String(200), nullable=True),
    column("fingerprint", sa.String(64)),
    sa.UniqueConstraint("version_id", "position", name="uq_genai_position"),
)
document_chunks.append_constraint(
    sa.Index(
        "ix_genai_chunk_fts",
        sa.func.to_tsvector(
            sa.literal_column("'simple'::regconfig"), document_chunks.c.body
        ),
        postgresql_using="gin",
    )
)
chunk_embeddings = table(
    "chunk_embeddings",
    link("chunk_id", "genai.document_chunks"),
    column("space", sa.String(64)),
    column("configuration"),
    column("dimension", sa.Integer),
    column("embedding", Vector()),
    sa.CheckConstraint(
        "vector_dims(embedding) = dimension", name="embedding_dimensions"
    ),
    sa.UniqueConstraint("chunk_id", "space", name="uq_genai_embedding"),
)
ingestion_runs = table(
    "ingestion_runs",
    link("knowledge_base_id", "genai.knowledge_bases"),
    link("version_id", "genai.document_versions", nullable=True),
    column("status", sa.String(15)),
    column("result"),
    timestamp("updated_at"),
    sa.CheckConstraint(
        "status IN ('PENDING','PROCESSING','COMPLETED','FAILED')",
        name="valid_ingestion_status",
    ),
)
conversations = table(
    "conversations",
    owner(),
    *source(),
    column("name", sa.String(120)),
    timestamp("archived_at"),
    timestamp("updated_at"),
)
conversation_messages = table(
    "conversation_messages",
    link("conversation_id", "genai.conversations"),
    column("role", sa.String(12)),
    column("body"),
    sa.CheckConstraint("role IN ('user','assistant')", name="valid_message_role"),
    sa.Index("ix_genai_conversation_messages", "conversation_id", "created_at"),
)
retrieval_runs = table(
    "retrieval_runs",
    owner(),
    *source(),
    link("conversation_id", "genai.conversations", nullable=True),
    column("mode", sa.String(15)),
    column("result"),
    sa.Index(
        "ix_genai_retrieval_owner_source", "owner_id", "source_type", "created_at"
    ),
)
response_citations = table(
    "response_citations",
    link("retrieval_id", "genai.retrieval_runs"),
    link("chunk_id", "genai.document_chunks", nullable=True),
    column("evidence_id", sa.Uuid),
    column("snapshot"),
    sa.UniqueConstraint("retrieval_id", "evidence_id", name="uq_genai_citation"),
)
llm_usage_records = table(
    "llm_usage_records",
    link("retrieval_id", "genai.retrieval_runs"),
    column("provider", sa.String(20)),
    column("model", sa.String(160)),
    column("usage"),
    column("latency_ms", sa.Float),
)
rag_evaluation_runs = table(
    "rag_evaluation_runs",
    owner(),
    *source(),
    column("result"),
)
TABLES = (
    knowledge_bases,
    documents,
    document_versions,
    document_chunks,
    chunk_embeddings,
    ingestion_runs,
    conversations,
    conversation_messages,
    retrieval_runs,
    response_citations,
    llm_usage_records,
    rag_evaluation_runs,
)
