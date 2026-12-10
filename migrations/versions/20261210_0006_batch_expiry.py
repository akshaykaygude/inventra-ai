"""Add product batches, append-only events, and expiry policies."""

import sqlalchemy as sa
from alembic import op

revision = "20261210_0006"
down_revision = "20261210_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_supplier_products_id_product", "supplier_products", ["id", "product_id"]
    )
    op.create_table(
        "product_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("supplier_product_id", sa.Uuid(), nullable=True),
        sa.Column("batch_number", sa.String(length=100), nullable=False),
        sa.Column("supplier_batch_number", sa.String(length=100), nullable=True),
        sa.Column("manufacturing_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "lifecycle_status",
            sa.Enum(
                "ACTIVE",
                "QUARANTINED",
                "RECALLED",
                "ARCHIVED",
                name="ck_product_batches_status",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            server_default="ACTIVE",
            nullable=False,
        ),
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
            "batch_number ~ '[^[:space:]]' AND batch_number !~ "
            "'^[[:space:]]|[[:space:]]$' AND batch_number = "
            "translate(batch_number, 'abcdefghijklmnopqrstuvwxyz', "
            "'ABCDEFGHIJKLMNOPQRSTUVWXYZ')",
            name="ck_product_batches_number",
        ),
        sa.CheckConstraint(
            "manufacturing_date <= expiry_date", name="ck_product_batches_dates"
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name="fk_product_batches_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_product_id", "product_id"],
            ["supplier_products.id", "supplier_products.product_id"],
            name="fk_product_batches_supplier_product",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id", "batch_number", name="uq_product_batches_number"
        ),
    )
    op.create_index(
        "ix_product_batches_expiry", "product_batches", ["expiry_date"], unique=False
    )
    op.create_index(
        "ix_product_batches_product_status",
        "product_batches",
        ["product_id", "lifecycle_status"],
        unique=False,
    )
    op.create_index(
        "ix_product_batches_status_expiry",
        "product_batches",
        ["lifecycle_status", "expiry_date"],
        unique=False,
    )
    op.create_index(
        "ix_product_batches_supplier_product",
        "product_batches",
        ["supplier_product_id"],
        unique=False,
    )
    op.create_table(
        "batch_lifecycle_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("changed_by_admin_id", sa.Uuid(), nullable=False),
        sa.Column(
            "event_type",
            sa.Enum(
                "CREATED",
                "TRANSITION",
                "EXPIRY_CORRECTION",
                name="ck_batch_events_type",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column(
            "previous_status",
            sa.Enum(
                "ACTIVE",
                "QUARANTINED",
                "RECALLED",
                "ARCHIVED",
                name="ck_batch_events_previous",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            sa.Enum(
                "ACTIVE",
                "QUARANTINED",
                "RECALLED",
                "ARCHIVED",
                name="ck_batch_events_new",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("previous_expiry_date", sa.Date(), nullable=True),
        sa.Column("corrected_expiry_date", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(event_type = 'CREATED' AND previous_status IS NULL AND new_status "
            "= 'ACTIVE' AND previous_expiry_date IS NULL AND "
            "corrected_expiry_date IS NULL) OR (event_type = 'TRANSITION' AND "
            "previous_status IS NOT NULL AND ((previous_status = 'ACTIVE' AND "
            "new_status IN ('QUARANTINED', 'RECALLED', 'ARCHIVED')) OR "
            "(previous_status = 'QUARANTINED' AND new_status IN ('ACTIVE', "
            "'RECALLED', 'ARCHIVED'))) AND previous_expiry_date IS NULL AND "
            "corrected_expiry_date IS NULL) OR (event_type = "
            "'EXPIRY_CORRECTION' AND previous_status IS NOT NULL AND "
            "previous_status = new_status AND new_status IN ('ACTIVE', "
            "'QUARANTINED') AND previous_expiry_date IS DISTINCT FROM "
            "corrected_expiry_date)",
            name="ck_batch_events_payload",
        ),
        sa.CheckConstraint("reason ~ '[^[:space:]]'", name="ck_batch_events_reason"),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["product_batches.id"],
            name="fk_batch_events_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["changed_by_admin_id"],
            ["admins.id"],
            name="fk_batch_events_admin",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_batch_events_batch_created",
        "batch_lifecycle_events",
        ["batch_id", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "expiry_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column(
            "near_expiry_days",
            sa.Integer(),
            server_default=sa.text("90"),
            nullable=False,
        ),
        sa.Column(
            "critical_expiry_days",
            sa.Integer(),
            server_default=sa.text("30"),
            nullable=False,
        ),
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
            "critical_expiry_days BETWEEN 0 AND near_expiry_days "
            "AND near_expiry_days <= 3650",
            name="ck_expiry_policies_thresholds",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name="fk_expiry_policies_product",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id",
            name="uq_expiry_policies_product",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.execute(
        """
        CREATE FUNCTION reject_batch_history_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Batch identity and history are immutable'
                USING ERRCODE = '23514', CONSTRAINT = TG_NAME;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER ck_batch_events_append_only "
        "BEFORE UPDATE OR DELETE ON batch_lifecycle_events FOR EACH ROW "
        "EXECUTE FUNCTION reject_batch_history_change()"
    )
    op.execute(
        "CREATE TRIGGER ck_product_batches_no_delete "
        "BEFORE DELETE ON product_batches FOR EACH ROW "
        "EXECUTE FUNCTION reject_batch_history_change()"
    )
    op.execute(
        "CREATE TRIGGER ck_product_batches_immutable "
        "BEFORE UPDATE ON product_batches FOR EACH ROW "
        "WHEN (OLD.id IS DISTINCT FROM NEW.id "
        "OR OLD.product_id IS DISTINCT FROM NEW.product_id "
        "OR OLD.batch_number IS DISTINCT FROM NEW.batch_number "
        "OR OLD.supplier_product_id IS DISTINCT FROM NEW.supplier_product_id "
        "OR OLD.created_at IS DISTINCT FROM NEW.created_at) "
        "EXECUTE FUNCTION reject_batch_history_change()"
    )


def downgrade() -> None:
    op.drop_table("expiry_policies")
    op.drop_table("batch_lifecycle_events")
    op.drop_table("product_batches")
    op.execute("DROP FUNCTION reject_batch_history_change()")
    op.drop_constraint(
        "uq_supplier_products_id_product", "supplier_products", type_="unique"
    )
