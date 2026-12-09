"""Create product and category master tables."""

import sqlalchemy as sa
from alembic import op

revision = "20261209_0003"
down_revision = "20261209_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create categories before products and install catalog constraints."""
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]' AND name = btrim(name)",
            name="ck_categories_name",
        ),
    )
    op.create_index(
        "uq_categories_name_ci", "categories", [sa.text("lower(name)")], unique=True
    )
    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("sku", sa.String(100), nullable=False),
        sa.Column("barcode", sa.String(100)),
        sa.Column("description", sa.Text()),
        sa.Column("brand", sa.String(150)),
        sa.Column("unit_of_measure", sa.String(30), nullable=False),
        sa.Column("cost_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("selling_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column(
            "requires_expiry_tracking",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name="fk_products_category",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("sku", name="uq_products_sku"),
        sa.UniqueConstraint("barcode", name="uq_products_barcode"),
        sa.CheckConstraint("name ~ '[^[:space:]]'", name="ck_products_name"),
        sa.CheckConstraint("sku ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_products_sku"),
        sa.CheckConstraint("barcode ~ '^[0-9]+$'", name="ck_products_barcode"),
        sa.CheckConstraint(
            "cost_price >= 0 AND cost_price <> 'NaN' "
            "AND selling_price >= 0 AND selling_price <> 'NaN'",
            name="ck_products_prices",
        ),
        sa.CheckConstraint(
            "currency IN ('INR', 'USD', 'EUR', 'GBP')", name="ck_products_currency"
        ),
        sa.CheckConstraint(
            "unit_of_measure IN ('each', 'box', 'pack', 'strip', 'bottle', 'vial', "
            "'tablet', 'capsule', 'g', 'kg', 'ml', 'l')",
            name="ck_products_unit",
        ),
    )
    op.create_index(
        "ix_products_category_active", "products", ["category_id", "is_active"]
    )
    op.create_index("ix_products_selling_price", "products", ["selling_price"])


def downgrade() -> None:
    """Remove products before their parent categories."""
    op.drop_table("products")
    op.drop_table("categories")
