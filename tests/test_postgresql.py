"""Integration tests for a disposable PostgreSQL database."""

from http import HTTPStatus

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.core.config import Settings

pytestmark = pytest.mark.postgresql


def test_postgresql_connection(postgres_engine: Engine) -> None:
    try:
        with postgres_engine.connect() as connection:
            assert connection.scalar(text("SELECT 1")) == 1
            assert connection.scalar(text("SELECT current_database()")) == (
                "inventra_ai_test"
            )
            assert connection.scalar(text("SHOW server_version"))
    except SQLAlchemyError:
        pytest.fail("Could not query the dedicated PostgreSQL database", pytrace=False)


def test_postgresql_readiness(postgres_settings: Settings) -> None:
    from inventra_ai.main import create_app

    with TestClient(create_app(postgres_settings)) as client:
        assert client.get("/api/v1/health").json() == {"status": "healthy"}
        response = client.get("/api/v1/health/ready")
    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ready", "database": "connected"}


def test_alembic_revision_round_trip(
    alembic_config: Config, postgres_engine: Engine
) -> None:
    command.upgrade(alembic_config, "head")
    try:
        command.check(alembic_config)
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261211_0012",
            )
            assert set(inspect(connection).get_table_names()) == {
                "alembic_version",
                "admins",
                "categories",
                "products",
                "warehouses",
                "storage_zones",
                "storage_bins",
                "suppliers",
                "supplier_contacts",
                "supplier_products",
                "product_batches",
                "batch_lifecycle_events",
                "expiry_policies",
                "inventory_balances",
                "stock_transactions",
                "stock_movements",
                "stock_receipt_layers",
                "reorder_policies",
                "customers",
                "purchase_orders",
                "purchase_order_items",
                "purchase_order_events",
                "goods_receipts",
                "goods_receipt_items",
                "sales_orders",
                "sales_order_items",
                "sales_order_events",
                "sales_dispatches",
                "sales_dispatch_items",
            }
            database = inspect(connection)
            assert "fact_daily_demand" in database.get_table_names(schema="analytics")
            assert "dataset_versions" in database.get_table_names(schema="analytics")
            assert len(database.get_table_names(schema="ml")) == 7
            indexes = {
                index["name"]: index for index in database.get_indexes("categories")
            }
            assert indexes["uq_categories_name_ci"]["unique"]
            assert database.get_foreign_keys("products")[0]["options"]["ondelete"] == (
                "RESTRICT"
            )
            for table, scope, target in (
                ("storage_zones", "warehouse_id", "warehouses"),
                ("storage_bins", "zone_id", "storage_zones"),
            ):
                foreign_key = database.get_foreign_keys(table)[0]
                assert foreign_key["referred_table"] == target
                assert foreign_key["options"]["ondelete"] == "RESTRICT"
                assert [scope, "code"] in [
                    entry["column_names"]
                    for entry in database.get_unique_constraints(table)
                ]

        command.downgrade(alembic_config, "20261211_0010")
        with postgres_engine.connect() as connection:
            assert "genai" not in inspect(connection).get_schema_names()
            assert connection.scalar(
                text("SELECT EXISTS (SELECT FROM pg_extension WHERE extname='vector')")
            )
        command.upgrade(alembic_config, "head")
        command.check(alembic_config)
        command.downgrade(alembic_config, "20261210_0009")
        with postgres_engine.connect() as connection:
            assert "ml" not in inspect(connection).get_schema_names()
            assert inspect(connection).has_table("dataset_versions", schema="analytics")
        command.upgrade(alembic_config, "head")
        command.check(alembic_config)
        command.downgrade(alembic_config, "20261210_0008")
        with postgres_engine.connect() as connection:
            database = inspect(connection)
            assert "analytics" not in database.get_schema_names()
            assert database.has_table("purchase_orders")
        command.upgrade(alembic_config, "head")
        command.check(alembic_config)
        command.downgrade(alembic_config, "20261210_0007")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261210_0007",
            )
            database = inspect(connection)
            assert database.has_table("stock_transactions")
            assert not database.has_table("purchase_orders")
            assert not database.has_table("sales_dispatches")
        command.upgrade(alembic_config, "head")
        command.check(alembic_config)
        command.downgrade(alembic_config, "20261210_0006")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261210_0006",
            )
            database = inspect(connection)
            assert database.has_table("product_batches")
            assert not database.has_table("inventory_balances")
            assert not database.has_table("stock_receipt_layers")
        command.upgrade(alembic_config, "head")
        command.check(alembic_config)
        command.downgrade(alembic_config, "20261210_0005")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261210_0005",
            )
            database = inspect(connection)
            assert database.has_table("supplier_products")
            assert not database.has_table("product_batches")
            assert not database.has_table("batch_lifecycle_events")
            assert not database.has_table("expiry_policies")
        command.upgrade(alembic_config, "head")
        command.check(alembic_config)
        command.downgrade(alembic_config, "20261209_0004")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261209_0004",
            )
            assert not inspect(connection).has_table("suppliers")
            assert inspect(connection).has_table("storage_bins")
        command.upgrade(alembic_config, "head")
        command.check(alembic_config)
        command.downgrade(alembic_config, "20261209_0003")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261209_0003",
            )
            assert set(inspect(connection).get_table_names()) == {
                "alembic_version",
                "admins",
                "categories",
                "products",
            }

        command.downgrade(alembic_config, "20261209_0002")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261209_0002",
            )
            assert set(inspect(connection).get_table_names()) == {
                "alembic_version",
                "admins",
            }

        command.downgrade(alembic_config, "20261209_0001")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261209_0001",
            )
            assert inspect(connection).get_table_names() == ["alembic_version"]

        command.upgrade(alembic_config, "head")
        with postgres_engine.connect() as connection:
            assert MigrationContext.configure(connection).get_current_heads() == (
                "20261211_0012",
            )
            assert inspect(connection).has_table("admins")
            assert inspect(connection).has_table("products")
            assert inspect(connection).has_table("storage_bins")
    finally:
        command.downgrade(alembic_config, "base")
    with postgres_engine.connect() as connection:
        assert MigrationContext.configure(connection).get_current_heads() == ()
