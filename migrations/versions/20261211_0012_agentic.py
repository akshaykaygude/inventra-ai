"""Add the agentic execution schema."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261211_0012"
down_revision = "20261211_0011"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SCHEMA agentic")
    op.execute("CREATE SCHEMA agentic_checkpoint")
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("workflow", sa.String(length=40), nullable=False),
        sa.Column("graph_version", sa.String(length=20), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("request_key", sa.String(length=100), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("request_payload", postgresql.JSONB(), nullable=True),
        sa.Column(
            "checkpoint_pruned", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_category", sa.String(length=40), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("source_type IN ('OPERATIONAL', 'SYNTHETIC')"),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["genai.conversations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["admins.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "source_type", "request_key"),
        schema="agentic",
    )
    op.create_table(
        "agent_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("task_key", sa.String(length=40), nullable=False),
        sa.Column("agent", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("dependencies", postgresql.JSONB(), nullable=False),
        sa.Column("plan", postgresql.JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agentic.agent_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "task_key"),
        schema="agentic",
    )
    op.create_table(
        "agent_execution_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agentic.agent_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        schema="agentic",
    )
    op.create_index(
        "ix_agent_execution_run",
        "agent_execution_events",
        ["run_id", "created_at"],
        unique=False,
        schema="agentic",
    )
    op.create_table(
        "agent_tool_calls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("tool", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("input_metadata", postgresql.JSONB(), nullable=False),
        sa.Column("output_metadata", postgresql.JSONB(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("retries", sa.Integer(), nullable=False),
        sa.Column("error_category", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agentic.agent_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["agentic.agent_tasks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "ordinal"),
        schema="agentic",
    )
    op.create_index(
        "ix_agent_tool_run",
        "agent_tool_calls",
        ["run_id", "created_at"],
        unique=False,
        schema="agentic",
    )
    op.create_table(
        "agent_recommendations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("requirement_key", sa.String(length=120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("content", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agentic.agent_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "requirement_key", "version"),
        schema="agentic",
    )
    op.create_table(
        "agent_approval_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("recommendation_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("source_type IN ('OPERATIONAL', 'SYNTHETIC')"),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["admins.id"],
        ),
        sa.ForeignKeyConstraint(
            ["recommendation_id"],
            ["agentic.agent_recommendations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agentic.agent_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("recommendation_id", "version"),
        schema="agentic",
    )
    op.create_index(
        "ix_agent_approval_scope",
        "agent_approval_requests",
        ["owner_id", "source_type", "status"],
        unique=False,
        schema="agentic",
    )
    op.create_table(
        "agent_approval_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["admins.id"],
        ),
        sa.ForeignKeyConstraint(
            ["approval_id"],
            ["agentic.agent_approval_requests.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("approval_id", "decision"),
        schema="agentic",
    )
    op.create_table(
        "agent_evaluation_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=15), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("metrics", postgresql.JSONB(), nullable=False),
        sa.Column("scenarios", postgresql.JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("source_type IN ('OPERATIONAL', 'SYNTHETIC')"),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["admins.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        schema="agentic",
    )
    op.create_index(
        "ix_agent_evaluation_scope",
        "agent_evaluation_runs",
        ["owner_id", "source_type", "created_at"],
        unique=False,
        schema="agentic",
    )

    op.execute("""
        CREATE FUNCTION agentic.reject_audit_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Agent audit records are append-only';
        END;
        $$
    """)
    for name in ("agent_execution_events", "agent_approval_events"):
        op.execute(f"""
            CREATE TRIGGER reject_audit_change
            BEFORE UPDATE OR DELETE OR TRUNCATE ON agentic.{name}
            FOR EACH STATEMENT EXECUTE FUNCTION agentic.reject_audit_change()
        """)


def downgrade():
    op.drop_table("agent_evaluation_runs", schema="agentic")
    op.drop_table("agent_approval_events", schema="agentic")
    op.drop_table("agent_approval_requests", schema="agentic")
    op.drop_table("agent_recommendations", schema="agentic")
    op.drop_table("agent_tool_calls", schema="agentic")
    op.drop_table("agent_execution_events", schema="agentic")
    op.drop_table("agent_tasks", schema="agentic")
    op.drop_table("agent_runs", schema="agentic")
    op.execute("DROP FUNCTION agentic.reject_audit_change()")
    op.execute("DROP SCHEMA agentic")
    op.execute("DROP SCHEMA agentic_checkpoint CASCADE")
