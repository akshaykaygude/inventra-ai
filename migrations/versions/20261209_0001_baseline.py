"""Record the empty PostgreSQL baseline."""

revision = "20261209_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Establish the baseline without creating business tables."""


def downgrade() -> None:
    """Remove the baseline revision marker through Alembic."""
