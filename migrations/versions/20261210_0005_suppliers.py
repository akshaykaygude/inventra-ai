"""Add procurement master data."""

import sqlalchemy as sa
from alembic import op

revision = "20261210_0005"
down_revision = "20261209_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("business_name", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("website", sa.String(length=500), nullable=True),
        sa.Column("gstin", sa.String(length=15), nullable=True),
        sa.Column("tax_id", sa.String(length=100), nullable=True),
        sa.Column("address_line_1", sa.String(length=255), nullable=False),
        sa.Column("address_line_2", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("country", sa.String(length=2), server_default="IN", nullable=False),
        sa.Column("postal_code", sa.String(length=20), nullable=True),
        sa.Column(
            "payment_terms_days",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_suppliers_code"),
        sa.CheckConstraint("country ~ '^[A-Z]{2}$'", name="ck_suppliers_country"),
        sa.CheckConstraint(
            "gstin IS NULL OR (country = 'IN' AND gstin ~ "
            "'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$')",
            name="ck_suppliers_gstin",
        ),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]' AND city ~ '[^[:space:]]' "
            "AND address_line_1 ~ '[^[:space:]]'",
            name="ck_suppliers_required",
        ),
        sa.CheckConstraint(
            "payment_terms_days >= 0", name="ck_suppliers_payment_terms"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_suppliers_code"),
    )
    op.create_index(
        "ix_suppliers_country_active",
        "suppliers",
        ["country", "is_active"],
        unique=False,
    )
    op.create_index("ix_suppliers_gstin", "suppliers", ["gstin"], unique=False)
    op.create_table(
        "supplier_contacts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("designation", sa.String(length=100), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column(
            "is_primary", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "COALESCE(email ~ '[^[:space:]]', false) OR "
            "COALESCE(phone ~ '[^[:space:]]', false)",
            name="ck_supplier_contacts_method",
        ),
        sa.CheckConstraint(
            "full_name ~ '[^[:space:]]'", name="ck_supplier_contacts_name"
        ),
        sa.CheckConstraint(
            "NOT is_primary OR is_active", name="ck_supplier_contacts_primary"
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name="fk_supplier_contacts_supplier",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_supplier_contacts_supplier_active",
        "supplier_contacts",
        ["supplier_id", "is_active"],
        unique=False,
    )
    op.create_index(
        "uq_supplier_contacts_active_primary",
        "supplier_contacts",
        ["supplier_id"],
        unique=True,
        postgresql_where=sa.text("is_active AND is_primary"),
    )
    op.create_table(
        "supplier_products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_sku", sa.String(length=100), nullable=True),
        sa.Column("purchase_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "currency", sa.String(length=3), server_default="INR", nullable=False
        ),
        sa.Column("lead_time_days", sa.Integer(), nullable=False),
        sa.Column(
            "minimum_order_quantity",
            sa.Numeric(precision=14, scale=3),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column(
            "is_preferred", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "currency IN ('INR', 'USD', 'EUR', 'GBP')",
            name="ck_supplier_products_currency",
        ),
        sa.CheckConstraint(
            "minimum_order_quantity > 0 AND minimum_order_quantity <> 'NaN'",
            name="ck_supplier_products_quantity",
        ),
        sa.CheckConstraint(
            "purchase_price >= 0 AND purchase_price <> 'NaN'",
            name="ck_supplier_products_price",
        ),
        sa.CheckConstraint(
            "NOT is_preferred OR is_active", name="ck_supplier_products_preferred"
        ),
        sa.CheckConstraint(
            "lead_time_days >= 0", name="ck_supplier_products_lead_time"
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name="fk_supplier_products_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name="fk_supplier_products_supplier",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "supplier_id", "product_id", name="uq_supplier_products_pair"
        ),
    )
    op.create_index(
        "ix_supplier_products_product_active",
        "supplier_products",
        ["product_id", "is_active"],
        unique=False,
    )
    op.create_index(
        "ix_supplier_products_supplier_active",
        "supplier_products",
        ["supplier_id", "is_active"],
        unique=False,
    )
    op.create_index(
        "uq_supplier_products_active_preferred",
        "supplier_products",
        ["product_id"],
        unique=True,
        postgresql_where=sa.text("is_active AND is_preferred"),
    )
    op.execute(
        """
        CREATE FUNCTION prevent_supplier_key_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Supplier record keys are immutable'
                USING ERRCODE = '23514', CONSTRAINT = TG_NAME;
        END;
        $$
        """
    )
    for table, keys in (
        ("suppliers", ("id", "code", "created_at")),
        ("supplier_contacts", ("id", "supplier_id", "created_at")),
        ("supplier_products", ("id", "supplier_id", "product_id", "created_at")),
    ):
        changed = " OR ".join(f"OLD.{key} IS DISTINCT FROM NEW.{key}" for key in keys)
        op.execute(
            f"CREATE TRIGGER ck_{table}_immutable BEFORE UPDATE ON {table} "
            f"FOR EACH ROW WHEN ({changed}) "
            "EXECUTE FUNCTION prevent_supplier_key_change()"
        )


def downgrade() -> None:
    op.drop_table("supplier_products")
    op.drop_table("supplier_contacts")
    op.drop_table("suppliers")
    op.execute("DROP FUNCTION prevent_supplier_key_change()")
