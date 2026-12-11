"""PostgreSQL registry, prediction history and monitoring metadata."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from inventra_ai.db.base import Base


def reference(name, table, *, nullable=False):
    return sa.Column(name, sa.Uuid, sa.ForeignKey(table + ".id"), nullable=nullable)


def value(name, kind=JSONB):
    return sa.Column(name, kind, nullable=False)


def table(name, *columns):
    return sa.Table(
        name,
        Base.metadata,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        *columns,
        schema="ml",
    )


def family():
    return value("family", sa.String(20))


def source():
    return value("source_type", sa.String(15))


def scope():
    return (
        sa.CheckConstraint(
            "family IN ('demand', 'expiry-risk', 'supplier-delay', 'anomaly')",
            name="valid_family",
        ),
        sa.CheckConstraint(
            "source_type IN ('SYNTHETIC', 'OPERATIONAL')", name="valid_source"
        ),
    )


training_runs = table(
    "training_runs",
    family(),
    source(),
    reference("dataset_id", "analytics.dataset_versions"),
    value("status", sa.String(20)),
    value("configuration"),
    value("result"),
    sa.Column(
        "updated_at",
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    ),
    sa.CheckConstraint(
        "status IN ('RUNNING', 'SUCCEEDED', 'NOT_TRAINABLE', 'FAILED')",
        name="valid_training_status",
    ),
    *scope(),
)

model_versions = table(
    "model_versions",
    reference("training_run_id", "ml.training_runs"),
    family(),
    source(),
    value("algorithm", sa.String(50)),
    value("artifact_checksum", sa.String(64)),
    value("contract"),
    value("parameters"),
    sa.UniqueConstraint("id", "family", "source_type", name="uq_ml_model_scope"),
    *scope(),
)

model_evaluations = table(
    "model_evaluations",
    reference("model_id", "ml.model_versions"),
    value("partition", sa.String(20)),
    value("results"),
    sa.UniqueConstraint("model_id", "partition", name="uq_ml_evaluation_partition"),
)

model_deployments = table(
    "model_deployments",
    value("model_id", sa.Uuid),
    family(),
    source(),
    value("status", sa.String(20)),
    reference("admin_id", "admins", nullable=True),
    sa.Column("ended_at", sa.DateTime(timezone=True)),
    sa.ForeignKeyConstraint(
        ["model_id", "family", "source_type"],
        [
            "ml.model_versions.id",
            "ml.model_versions.family",
            "ml.model_versions.source_type",
        ],
        name="fk_ml_deployment_scope",
    ),
    sa.CheckConstraint(
        "status IN ('CANDIDATE', 'VALIDATED', 'ACTIVE', 'RETIRED', 'REJECTED')",
        name="valid_deployment_status",
    ),
    sa.CheckConstraint(
        "status <> 'ACTIVE' OR admin_id IS NOT NULL", name="active_has_admin"
    ),
    sa.Index(
        "uq_ml_active_scope",
        "family",
        "source_type",
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE' AND ended_at IS NULL"),
    ),
    *scope(),
)

prediction_runs = table(
    "prediction_runs",
    reference("model_id", "ml.model_versions"),
    reference("dataset_id", "analytics.dataset_versions"),
    reference("admin_id", "admins", nullable=True),
    value("fingerprint", sa.String(64)),
    value("summary"),
    sa.Index("ix_ml_prediction_fingerprint", "fingerprint"),
)

predictions = table(
    "predictions",
    reference("run_id", "ml.prediction_runs"),
    value("subject"),
    value("provenance"),
    value("result"),
    sa.Index("ix_ml_predictions_run", "run_id"),
)

model_monitoring_results = table(
    "model_monitoring_results",
    reference("model_id", "ml.model_versions"),
    value("results"),
    sa.Index("ix_ml_monitoring_model_date", "model_id", "created_at"),
)

TABLES = (
    training_runs,
    model_versions,
    model_evaluations,
    model_deployments,
    prediction_runs,
    predictions,
    model_monitoring_results,
)
