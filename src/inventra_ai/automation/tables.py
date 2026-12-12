"""Application-owned automation metadata."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from inventra_ai.db.base import Base

SCHEMA = "automation"


def table(name, *columns):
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
        *columns,
        schema=SCHEMA,
    )


def string(name, size=128, **kwargs):
    return sa.Column(name, sa.String(size), nullable=False, **kwargs)


def date(name, nullable=True):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def json(name):
    return sa.Column(name, JSONB, nullable=False)


def fk(name, target):
    return sa.Column(
        name,
        sa.Uuid,
        sa.ForeignKey(f"automation.{target}.id"),
        nullable=False,
        index=True,
    )


definitions = table(
    "workflow_definitions",
    string("workflow", unique=True),
    sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.false()),
    string("schedule", 80),
    date("updated_at", False),
)

runs = table(
    "workflow_runs",
    string("workflow"),
    sa.Column("version", sa.Integer, nullable=False),
    string("source", 16),
    string("trigger", 16),
    string("actor"),
    string("request_key"),
    json("request_payload"),
    string("fingerprint", 64),
    sa.Column("execution_id", sa.String(128)),
    string("status", 16),
    sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
    json("result"),
    sa.Column("error_category", sa.String(32)),
    date("started_at"),
    date("finished_at"),
    sa.CheckConstraint("source IN ('operational', 'synthetic')", name="ck_run_source"),
    sa.UniqueConstraint("workflow", "source", "actor", "request_key"),
    sa.Index("ix_automation_runs_source_created", "source", "created_at", "id"),
)

events = table(
    "workflow_execution_events",
    fk("run_id", "workflow_runs"),
    string("kind", 32),
    json("details"),
)

alerts = table(
    "automation_alerts",
    fk("run_id", "workflow_runs"),
    string("source", 16),
    string("fingerprint", 64, unique=True),
    string("severity", 16),
    json("details"),
    date("last_seen_at", False),
    date("notified_at", False),
    date("resolved_at"),
    sa.Column("suppressed", sa.Integer, nullable=False, server_default="0"),
)

deliveries = table(
    "notification_deliveries",
    fk("alert_id", "automation_alerts"),
    string("destination"),
    string("channel", 16),
    string("status", 16),
    date("read_at"),
    date("acknowledged_at"),
    date("dismissed_at"),
    sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
)

preferences = table(
    "notification_preferences",
    string("actor"),
    string("source", 16),
    sa.Column("enabled", sa.Boolean, nullable=False),
    sa.UniqueConstraint("actor", "source"),
)

reports = table(
    "automation_reports",
    fk("run_id", "workflow_runs"),
    string("source", 16),
    string("kind", 32),
    string("checksum", 64),
    json("contents"),
    sa.UniqueConstraint("run_id", "kind"),
)

webhooks = table(
    "webhook_events",
    fk("run_id", "workflow_runs"),
    string("event_key", unique=True),
    string("actor"),
    string("fingerprint", 64),
)
