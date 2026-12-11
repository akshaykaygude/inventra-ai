"""Application-owned execution and advisory records."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from inventra_ai.db.base import Base

SCHEMA = "agentic"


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
        schema=SCHEMA,
    )


def field(name, kind=JSONB, *, nullable=False):
    return sa.Column(name, kind, nullable=nullable)


def link(name, target, *, nullable=False):
    return sa.Column(name, sa.Uuid, sa.ForeignKey(f"{target}.id"), nullable=nullable)


def scope():
    return (
        link("owner_id", "admins"),
        field("source_type", sa.String(15)),
        sa.CheckConstraint("source_type IN ('OPERATIONAL', 'SYNTHETIC')"),
    )


def run_link():
    return link("run_id", "agentic.agent_runs")


def timestamp(name, *, nullable=False):
    return field(name, sa.DateTime(timezone=True), nullable=nullable)


runs = table(
    "agent_runs",
    *scope(),
    link("conversation_id", "genai.conversations", nullable=True),
    field("workflow", sa.String(40)),
    field("graph_version", sa.String(20)),
    field("mode", sa.String(20)),
    field("status", sa.String(30)),
    field("request_key", sa.String(100)),
    field("request_hash", sa.String(64)),
    field("request_payload", nullable=True),
    sa.Column(
        "checkpoint_pruned", sa.Boolean, nullable=False, server_default=sa.false()
    ),
    field("result", nullable=True),
    field("duration_ms", sa.Integer, nullable=True),
    field("error_category", sa.String(40), nullable=True),
    timestamp("updated_at"),
    sa.UniqueConstraint("owner_id", "source_type", "request_key"),
)
tasks = table(
    "agent_tasks",
    run_link(),
    field("task_key", sa.String(40)),
    field("agent", sa.String(30)),
    field("status", sa.String(30)),
    field("dependencies"),
    field("plan"),
    timestamp("updated_at"),
    sa.UniqueConstraint("run_id", "task_key"),
)
events = table(
    "agent_execution_events",
    run_link(),
    field("kind", sa.String(40)),
    field("details"),
    sa.Index("ix_agent_execution_run", "run_id", "created_at"),
)
tool_calls = table(
    "agent_tool_calls",
    run_link(),
    link("task_id", "agentic.agent_tasks"),
    field("ordinal", sa.Integer),
    field("tool", sa.String(60)),
    field("status", sa.String(30)),
    field("input_metadata"),
    field("output_metadata"),
    field("duration_ms", sa.Integer),
    field("retries", sa.Integer),
    field("error_category", sa.String(40), nullable=True),
    sa.UniqueConstraint("task_id", "ordinal"),
    sa.Index("ix_agent_tool_run", "run_id", "created_at"),
)
recommendations = table(
    "agent_recommendations",
    run_link(),
    field("requirement_key", sa.String(120)),
    field("version", sa.Integer),
    field("checksum", sa.String(64)),
    field("content"),
    field("status", sa.String(30)),
    timestamp("expires_at"),
    timestamp("updated_at"),
    sa.UniqueConstraint("run_id", "requirement_key", "version"),
)
approvals = table(
    "agent_approval_requests",
    run_link(),
    link("recommendation_id", "agentic.agent_recommendations"),
    *scope(),
    field("version", sa.Integer),
    field("checksum", sa.String(64)),
    field("status", sa.String(30)),
    timestamp("expires_at"),
    timestamp("updated_at"),
    sa.UniqueConstraint("recommendation_id", "version"),
    sa.Index("ix_agent_approval_scope", "owner_id", "source_type", "status"),
)
approval_events = table(
    "agent_approval_events",
    link("approval_id", "agentic.agent_approval_requests"),
    link("actor_id", "admins"),
    field("decision", sa.String(30)),
    field("checksum", sa.String(64)),
    sa.UniqueConstraint("approval_id", "decision"),
)
evaluations = table(
    "agent_evaluation_runs",
    *scope(),
    field("mode", sa.String(20)),
    field("metrics"),
    field("scenarios"),
    timestamp("updated_at"),
    sa.Index("ix_agent_evaluation_scope", "owner_id", "source_type", "created_at"),
)
