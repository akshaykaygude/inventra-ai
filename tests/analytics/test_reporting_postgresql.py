"""BI validation against the actual DEV-018 schema and artifacts."""

from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from inventra_ai.api.v1.analytics import REPORT_PATHS
from inventra_ai.core.security import create_access_token
from inventra_ai.data_engineering.config import PipelineConfig
from inventra_ai.data_engineering.contracts.analytics import dataset_versions
from inventra_ai.data_engineering.pipelines.run import run
from inventra_ai.data_engineering.synthetic.generator import FIXTURE
from inventra_ai.models import Admin
from tests.test_batches_postgresql import batch_schema as batch_schema
from tests.test_batches_postgresql import client as client
from tests.test_orders_postgresql import exercise_orders
from tests.test_supplier_postgresql import ROOT

pytestmark = pytest.mark.postgresql
BASE = ROOT + "/analytics"


def read(client, path, source="SYNTHETIC", **params):
    response = client.get(BASE + "/" + path, params={"source_type": source, **params})
    assert response.status_code == 200, (path, response.text)
    return response.json()


def test_bi_synthetic_dashboard_charts_eda_and_exports(
    client, postgres_engine, tmp_path, monkeypatch
):
    config_path = tmp_path / "bi.toml"
    config_path.write_text(
        f'artifact_root = "{tmp_path.as_posix()}"\nmin_samples = 2\n'
    )
    monkeypatch.setenv("INVENTRA_ANALYTICS_CONFIG", str(config_path))
    result = run(
        postgres_engine,
        PipelineConfig(artifact_root=tmp_path),
        "SYNTHETIC",
        profile=FIXTURE,
    )
    headers = client.headers.pop("Authorization")
    assert client.get(BASE + "/dashboard").status_code == 401
    client.headers["Authorization"] = "Bearer invalid"
    assert client.get(BASE + "/dashboard").status_code == 401
    with postgres_engine.connect() as connection:
        inactive = connection.scalar(select(Admin.id).where(~Admin.is_active))
    token = create_access_token(inactive, client.app.state.settings)
    client.headers["Authorization"] = "Bearer " + token
    assert client.get(BASE + "/dashboard").status_code == 403
    client.headers["Authorization"] = headers
    assert client.get(BASE + "/dashboard").status_code == 422
    assert (
        client.get(
            BASE + "/dashboard",
            params={
                "source_type": "SYNTHETIC",
                "date_from": "2019-01-01",
                "date_to": "2025-03-06",
            },
        ).status_code
        == 422
    )
    for path in REPORT_PATHS:
        payload = read(client, path, date_from="2025-01-01")
        assert payload["source_type"] == "SYNTHETIC"
        assert payload["freshness"]["run_id"] == result["run_id"]
    assert read(client, "kpis", "OPERATIONAL")["data"]["sales_values"] == []
    for chart in (
        "line",
        "bar",
        "stacked-bar",
        "donut",
        "histogram",
        "box",
        "correlation",
        "abc-pareto",
        "abc-xyz",
        "expiry-timeline",
    ):
        chart_spec = read(client, "charts/" + chart, date_from="2025-01-01")["data"][
            "figure"
        ]
        assert "data" in chart_spec and chart_spec["layout"]["title"]["text"]
    external = client.get(
        BASE + "/charts/not-a-chart", params={"source_type": "SYNTHETIC"}
    )
    assert external.status_code == 422
    with postgres_engine.connect() as connection:
        datasets = connection.execute(
            select(
                dataset_versions.c.id,
                dataset_versions.c.dataset_name,
                dataset_versions.c.manifest,
            )
        ).all()
    assert len(datasets) == 4
    for data_id, name, manifest in datasets:
        payload = read(client, f"eda/{data_id}", training_only=True)["data"]
        assert payload["rows"] == manifest["split_counts"]["train"]
        assert payload["dataset_name"] == name
        assert (
            client.get(
                BASE + f"/eda/{data_id}",
                params={
                    "source_type": "OPERATIONAL",
                },
            ).status_code
            == 404
        )
    for fmt in ("csv", "xlsx"):
        response = client.get(
            BASE + "/reports/sales/export",
            params={"source_type": "SYNTHETIC", "format": fmt},
        )
        assert response.status_code == 200, response.text
        if fmt == "xlsx":
            workbook = load_workbook(BytesIO(response.content), read_only=True)
            assert workbook.sheetnames == ["Report metadata", "Sales summary"]
            workbook.close()
        else:
            assert "gross_fulfilled_sales_value" in response.content.decode("utf-8-sig")
    data_id, name, manifest = datasets[0]
    artifact = (
        tmp_path / "features" / "synthetic" / manifest["bundle"] / (name + ".parquet")
    )
    with artifact.open("ab") as stream:
        stream.write(b"corruption")
    assert (
        client.get(
            BASE + f"/eda/{data_id}", params={"source_type": "SYNTHETIC"}
        ).status_code
        == 422
    )
    config_path.write_text(
        f'artifact_root = "{tmp_path.as_posix()}"\n'
        "min_samples = 2\nmax_export_rows = 1\nmax_chart_points = 3\n"
    )
    assert (
        client.get(
            BASE + "/reports/supplier/export",
            params={
                "source_type": "SYNTHETIC",
            },
        ).status_code
        == 422
    )
    limited = read(client, "charts/line")["data"]["figure"]
    assert len(limited["data"][0]["x"]) == 3
    assert (
        client.get(
            BASE + "/charts/correlation",
            params={
                "source_type": "SYNTHETIC",
            },
        ).status_code
        == 422
    )
    empty = read(client, "charts/line", "OPERATIONAL")["data"]["figure"]
    assert empty["data"][0]["x"] == []


def test_bi_reconciles_posted_operational_workflow(client, postgres_engine, tmp_path):
    exercise_orders(client)
    run(
        postgres_engine,
        PipelineConfig(artifact_root=tmp_path),
        "OPERATIONAL",
        source_engine=postgres_engine,
    )
    result = read(client, "kpis", "OPERATIONAL")["data"]
    assert Decimal(result["sales_values"][0]["gross_fulfilled_sales_value"]) == 2400
    assert Decimal(result["receipt_values"][0]["purchase_receipt_value"]) == 5000
    assert Decimal(result["sales_quantities"][0]["order_fulfillment_rate"]) == 1
    assert Decimal(result["stock"][0]["quantity_on_hand"]) == 70
    procurement = read(client, "procurement/summary", "OPERATIONAL")["data"]["items"]
    assert procurement[0]["split_delivery_lines"] == 1
    assert Decimal(procurement[0]["order_completion_rate"]) == 1
    sales = read(client, "sales/trends", "OPERATIONAL", grain="month")["data"]["items"]
    assert date.fromisoformat(sales[0]["period"]).day == 1
    assert read(client, "kpis")["data"]["sales_values"] == []
