"""Create the administrators table."""

import sqlalchemy as sa
from alembic import op

revision = "20261209_0002"
down_revision = "20261209_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the Admin schema and normalized email constraint."""
    op.create_table(
        "admins",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_admins_email"),
        sa.CheckConstraint(
            """email = lower(email COLLATE "C") AND email !~ '[[:space:]]'
            AND email <> ''""",
            name="ck_admins_normalized_email",
        ),
    )


def downgrade() -> None:
    """Remove the administrators table."""
    op.drop_table("admins")
