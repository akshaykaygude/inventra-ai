"""Add inventory balances, posting ledger, receipt layers and reorder policies."""

import sqlalchemy as sa
from alembic import op

revision = "20261210_0007"
down_revision = "20261210_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_product_batch_identity", "product_batches", ["id", "product_id"]
    )
    op.create_table(
        "inventory_balances",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("storage_bin_id", sa.Uuid(), nullable=False),
        sa.Column(
            "quantity_on_hand",
            sa.Numeric(precision=18, scale=3),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quantity_on_hand >= 0 AND quantity_on_hand <> 'NaN'",
            name="ck_inventory_balance_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id", "product_id"],
            ["product_batches.id", "product_batches.product_id"],
            name="fk_inventory_balance_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name="fk_inventory_balance_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["storage_bin_id"],
            ["storage_bins.id"],
            name="fk_inventory_balance_bin",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "product_id", "storage_bin_id", name="uq_inventory_balance_identity"
        ),
        sa.UniqueConstraint(
            "product_id",
            "batch_id",
            "storage_bin_id",
            name="uq_inventory_balance_scope",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        "ix_inventory_balance_batch", "inventory_balances", ["batch_id"], unique=False
    )
    op.create_index(
        "ix_inventory_balance_bin",
        "inventory_balances",
        ["storage_bin_id"],
        unique=False,
    )
    op.create_table(
        "stock_transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transaction_number", sa.String(length=100), nullable=False),
        sa.Column(
            "transaction_type",
            sa.Enum(
                "STOCK_IN",
                "STOCK_OUT",
                "TRANSFER",
                "ADJUSTMENT_IN",
                "ADJUSTMENT_OUT",
                name="ck_stock_type",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column(
            "operation",
            sa.String(30),
            sa.Computed(
                "CASE WHEN transaction_type IN ('ADJUSTMENT_IN', 'ADJUSTMENT_OUT') "
                "THEN 'ADJUSTMENT' ELSE transaction_type END",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("reference_type", sa.String(length=50), nullable=True),
        sa.Column("reference_number", sa.String(length=100), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("performed_by_admin_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "reason ~ '[^[:space:]]'",
            name="ck_stock_transaction_reason",
        ),
        sa.CheckConstraint(
            "request_fingerprint ~ '^[a-f0-9]{64}$'",
            name="ck_stock_fingerprint",
        ),
        sa.ForeignKeyConstraint(
            ["performed_by_admin_id"],
            ["admins.id"],
            name="fk_stock_transaction_admin",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "performed_by_admin_id",
            "operation",
            "idempotency_key",
            name="uq_stock_transaction_request",
        ),
        sa.UniqueConstraint("transaction_number", name="uq_stock_transaction_number"),
    )
    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("inventory_balance_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("storage_bin_id", sa.Uuid(), nullable=False),
        sa.Column(
            "movement_direction",
            sa.Enum(
                "IN",
                "OUT",
                name="ck_stock_direction",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("quantity", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("quantity_before", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("quantity_after", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(movement_direction = 'IN' AND quantity_after = quantity_before "
            "+ quantity) OR (movement_direction = 'OUT' AND quantity_after = "
            "quantity_before - quantity)",
            name="ck_stock_movement_arithmetic",
        ),
        sa.CheckConstraint(
            "quantity > 0 AND quantity_before >= 0 AND quantity_after >= 0 "
            "AND quantity <> 'NaN' AND quantity_before <> 'NaN' AND "
            "quantity_after <> 'NaN'",
            name="ck_stock_movement_quantities",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id", "product_id"],
            ["product_batches.id", "product_batches.product_id"],
            name="fk_stock_movement_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["inventory_balance_id", "product_id", "storage_bin_id"],
            [
                "inventory_balances.id",
                "inventory_balances.product_id",
                "inventory_balances.storage_bin_id",
            ],
            name="fk_stock_movement_balance",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["transaction_id"],
            ["stock_transactions.id"],
            name="fk_stock_movement_transaction",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "transaction_id", "position", name="uq_stock_movement_position"
        ),
    )
    op.create_index(
        "ix_stock_movement_balance",
        "stock_movements",
        ["inventory_balance_id"],
        unique=False,
    )
    op.create_index(
        "ix_stock_movement_bin", "stock_movements", ["storage_bin_id"], unique=False
    )
    op.create_index(
        "ix_stock_movement_product", "stock_movements", ["product_id"], unique=False
    )
    op.create_table(
        "reorder_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("minimum_stock", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("reorder_point", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("maximum_stock", sa.Numeric(precision=18, scale=3), nullable=True),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "minimum_stock >= 0 AND minimum_stock <= reorder_point AND "
            "minimum_stock <> 'NaN' AND reorder_point <> 'NaN' AND "
            "(maximum_stock IS NULL OR (reorder_point <= maximum_stock AND "
            "maximum_stock <> 'NaN'))",
            name="ck_reorder_policy_thresholds",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name="fk_reorder_policy_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouses.id"],
            name="fk_reorder_policy_warehouse",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id", "warehouse_id", name="uq_reorder_policy_scope"
        ),
    )
    op.create_index(
        "ix_reorder_policy_warehouse_active",
        "reorder_policies",
        ["warehouse_id", "is_active"],
        unique=False,
    )
    op.create_table(
        "stock_receipt_layers",
        sa.Column("balance_id", sa.Uuid(), nullable=False),
        sa.Column("origin_movement_id", sa.Uuid(), nullable=False),
        sa.Column(
            "quantity_remaining", sa.Numeric(precision=18, scale=3), nullable=False
        ),
        sa.CheckConstraint(
            "quantity_remaining >= 0 AND quantity_remaining <> 'NaN'",
            name="ck_stock_receipt_layer_quantity",
        ),
        sa.ForeignKeyConstraint(
            ["balance_id"],
            ["inventory_balances.id"],
            name="fk_stock_layer_balance",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["origin_movement_id"],
            ["stock_movements.id"],
            name="fk_stock_layer_origin",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("balance_id", "origin_movement_id"),
    )
    op.create_index(
        "ix_stock_receipt_layer_origin",
        "stock_receipt_layers",
        ["origin_movement_id"],
        unique=False,
    )
    op.execute("""
        CREATE FUNCTION reject_stock_history_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Posted stock history is immutable'
                USING ERRCODE = '23514', CONSTRAINT = TG_NAME;
        END;
        $$
    """)
    for table in ("stock_movements", "stock_transactions"):
        op.execute(
            f"CREATE TRIGGER ck_{table}_append_only BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_stock_history_change()"
        )
    op.execute(
        "CREATE TRIGGER ck_inventory_balance_identity "
        "BEFORE UPDATE ON inventory_balances FOR EACH ROW WHEN "
        "(OLD.id IS DISTINCT FROM NEW.id "
        "OR OLD.product_id IS DISTINCT FROM NEW.product_id "
        "OR OLD.batch_id IS DISTINCT FROM NEW.batch_id "
        "OR OLD.storage_bin_id IS DISTINCT FROM NEW.storage_bin_id) "
        "EXECUTE FUNCTION reject_stock_history_change()"
    )
    op.execute("""
        CREATE FUNCTION check_stock_movement_batch() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM inventory_balances
                WHERE id = NEW.inventory_balance_id
                AND batch_id IS NOT DISTINCT FROM NEW.batch_id
            ) THEN
                RAISE EXCEPTION 'Movement and balance batch must match'
                    USING ERRCODE = '23503',
                          CONSTRAINT = 'fk_stock_movement_balance_batch';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute(
        "CREATE TRIGGER ck_stock_movement_batch BEFORE INSERT ON stock_movements "
        "FOR EACH ROW EXECUTE FUNCTION check_stock_movement_batch()"
    )


def downgrade() -> None:
    op.drop_table("stock_receipt_layers")
    op.drop_table("reorder_policies")
    op.drop_table("stock_movements")
    op.drop_table("stock_transactions")
    op.drop_table("inventory_balances")
    op.execute("DROP FUNCTION check_stock_movement_batch()")
    op.execute("DROP FUNCTION reject_stock_history_change()")
    op.drop_constraint("uq_product_batch_identity", "product_batches", type_="unique")
