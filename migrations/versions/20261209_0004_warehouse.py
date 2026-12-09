"""Create warehouses, storage zones and storage bins."""

import sqlalchemy as sa
from alembic import op

revision = "20261209_0004"
down_revision = "20261209_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "warehouses",
        sa.Column("address_line_1", sa.String(length=255), nullable=False),
        sa.Column("address_line_2", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("country", sa.String(length=2), server_default="IN", nullable=False),
        sa.Column("postal_code", sa.String(length=20), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.true(), nullable=False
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
            "address_line_1 ~ '[^[:space:]]' AND city ~ '[^[:space:]]'",
            name="ck_warehouses_address",
        ),
        sa.CheckConstraint(
            "code ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_warehouses_code"
        ),
        sa.CheckConstraint("country ~ '^[A-Z]{2}$'", name="ck_warehouses_country"),
        sa.CheckConstraint("name ~ '[^[:space:]]'", name="ck_warehouses_name"),
        sa.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL "
            "AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="ck_warehouses_coordinates",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_warehouses_code"),
    )
    op.create_index("ix_warehouses_country", "warehouses", ["country"], unique=False)
    op.create_table(
        "storage_zones",
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("storage_type", sa.String(length=30), nullable=False),
        sa.Column("min_temperature_c", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("max_temperature_c", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.true(), nullable=False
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
            "(min_temperature_c IS NULL AND max_temperature_c IS NULL "
            "AND storage_type NOT IN ('REFRIGERATED', 'FROZEN')) OR "
            "(min_temperature_c IS NOT NULL AND max_temperature_c IS NOT NULL "
            "AND min_temperature_c >= -273.15 AND max_temperature_c <= 9999.99 "
            "AND min_temperature_c <= max_temperature_c)",
            name="ck_storage_zones_temperature",
        ),
        sa.CheckConstraint(
            "code ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_storage_zones_code"
        ),
        sa.CheckConstraint("name ~ '[^[:space:]]'", name="ck_storage_zones_name"),
        sa.CheckConstraint(
            "storage_type IN ('GENERAL', 'AMBIENT', 'REFRIGERATED', 'FROZEN', "
            "'QUARANTINE', 'DAMAGED', 'RETURNS')",
            name="ck_storage_zones_type",
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouses.id"],
            name="fk_storage_zones_warehouse",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "warehouse_id", "code", name="uq_storage_zones_warehouse_code"
        ),
    )
    op.create_index(
        "ix_storage_zones_warehouse_active",
        "storage_zones",
        ["warehouse_id", "is_active"],
        unique=False,
    )
    op.create_table(
        "storage_bins",
        sa.Column("zone_id", sa.Uuid(), nullable=False),
        sa.Column("aisle", sa.String(length=50), nullable=True),
        sa.Column("rack", sa.String(length=50), nullable=True),
        sa.Column("shelf", sa.String(length=50), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.true(), nullable=False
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
            "code ~ '^[A-Z0-9][A-Z0-9._-]*$'", name="ck_storage_bins_code"
        ),
        sa.CheckConstraint("name ~ '[^[:space:]]'", name="ck_storage_bins_name"),
        sa.ForeignKeyConstraint(
            ["zone_id"],
            ["storage_zones.id"],
            name="fk_storage_bins_zone",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("zone_id", "code", name="uq_storage_bins_zone_code"),
    )
    op.create_index(
        "ix_storage_bins_zone_active",
        "storage_bins",
        ["zone_id", "is_active"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("storage_bins")
    op.drop_table("storage_zones")
    op.drop_table("warehouses")
