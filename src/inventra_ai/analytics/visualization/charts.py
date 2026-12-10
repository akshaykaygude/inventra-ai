"""Bounded Plotly figure specifications for BI consumers."""

import json
from collections import Counter
from decimal import Decimal

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from inventra_ai.analytics.segmentation.classify import abc, combine_segments, xyz
from inventra_ai.analytics.services.business import (
    UNIT,
    expiry,
    groups,
    sales,
    stock_totals,
)
from inventra_ai.analytics.statistics.describe import correlation
from inventra_ai.services.catalog import CatalogValidationError

CLASSES_ABC = ("A", "B", "C")
CLASSES_XYZ = ("X", "Y", "Z")


def _number(value):
    return float(value) if isinstance(value, Decimal) else value


def encode_figure(figure, title, x, y):
    figure.update_layout(title=title, xaxis_title=x, yaxis_title=y, template="none")
    return json.loads(figure.to_json())


def _select_unit(rows, keys):
    found = {tuple(row[key] for key in keys) for row in rows}
    if len(found) > 1:
        raise CatalogValidationError(
            "Select a single compatible unit or currency for this chart"
        )
    return next(iter(found), ())


def figure(repo, chart, *, statistics):
    limit = repo.config.max_chart_points
    fig = go.Figure()
    if chart in {"line", "bar", "stacked-bar"}:
        rows = sales(repo, trends=True)
        if chart == "line":
            scope = _select_unit(rows, ("currency", UNIT))
            rows = rows[:limit]
            fig.add_scatter(
                x=[r["period"] for r in rows],
                y=[_number(r["gross_fulfilled_sales_value"]) for r in rows],
                customdata=[
                    str(r["gross_fulfilled_sales_value"])
                    if r["gross_fulfilled_sales_value"] is not None
                    else ""
                    for r in rows
                ],
                hovertemplate="%{x}<br>%{customdata}<extra></extra>",
                name="Fulfilled value",
                mode="lines+markers",
            )
            title, x, y = (
                "Gross fulfilled sales",
                "Period",
                scope[0] if scope else "Currency",
            )
        else:
            scope = _select_unit(rows, ("currency", UNIT))
            rows = rows[: max(1, limit // (2 if chart == "stacked-bar" else 1))]
            fields = [("fulfilled_sales_quantity", "Fulfilled")]
            if chart == "stacked-bar":
                fields = [
                    ("cohort_fulfilled_quantity", "Cohort fulfilled"),
                    ("cohort_unfulfilled", "Cohort unfulfilled"),
                ]
                for row in rows:
                    ordered, posted = (
                        row["confirmed_demand_quantity"],
                        row["cohort_fulfilled_quantity"],
                    )
                    row["cohort_unfulfilled"] = (
                        ordered - posted if ordered is not None else None
                    )
                fig.update_layout(barmode="stack")
            for field, label in fields[:limit]:
                fig.add_bar(
                    x=[r["period"] for r in rows],
                    y=[_number(r[field]) for r in rows],
                    name=label,
                )
            title, x, y = (
                "Sales quantities",
                "Period",
                scope[-1] if scope else "Quantity",
            )
    elif chart in {"donut", "expiry-timeline"}:
        rows, _ = expiry(repo, calendar=chart == "expiry-timeline")
        unit = _select_unit(rows, (UNIT,))
        if chart == "donut":
            by_status = groups(rows, ("expiry_classification",))
            pairs = sorted(
                (
                    key[0] or "Unavailable",
                    stock_totals(values, (UNIT,))[0]["quantity_on_hand"],
                )
                for key, values in by_status.items()
            )[:limit]
            fig.add_pie(
                labels=[r[0] for r in pairs],
                values=[_number(r[1]) for r in pairs],
                hole=0.4,
            )
            title, x, y = "Batch stock by expiry status", None, None
            fig.update_traces(
                hovertemplate="%{label}<br>%{value} " + (unit[0] if unit else "")
            )
        else:
            timeline = sorted(groups(rows, ("expiry_date",)).items())[:limit]
            fig.add_bar(
                x=[key[0] for key, _ in timeline],
                y=[
                    _number(sum(r["quantity_on_hand"] for r in items))
                    for _, items in timeline
                ],
                name="Physical stock",
            )
            title, x, y = (
                "Upcoming expiry exposure",
                "Expiry date",
                unit[0] if unit else "Quantity",
            )
    elif chart in {"histogram", "box", "correlation"}:
        rows, field, pairing = statistics(repo)
        scopes = _select_unit(rows, (UNIT,))
        if chart == "correlation":
            if limit < 4:
                raise CatalogValidationError(
                    "The correlation chart requires a four-point limit"
                )
            pairs = [
                r for r in rows if r[field] is not None and r[pairing] is not None
            ][:limit]
            peers = correlation(
                [r[field] for r in pairs],
                [r[pairing] for r in pairs],
                repo.config.min_samples,
            )
            fig.add_heatmap(
                x=[field, pairing],
                y=[field, pairing],
                z=[[1, peers["pearson"]], [peers["pearson"], 1]]
                if peers["pearson"] is not None
                else [[None, None], [None, None]],
                zmin=-1,
                zmax=1,
                colorscale="RdBu",
            )
            title, x, y = "Pearson correlation", None, None
        else:
            points = [_number(r[field]) for r in rows if r[field] is not None][:limit]
            if chart == "histogram":
                fig.add_histogram(x=points, name=field)
            else:
                fig.add_box(x=points, name=field)
            title, x, y = (
                field.replace("_", " ").capitalize(),
                scopes[0] if scopes else field,
                None,
            )
    elif chart == "abc-pareto":
        rows = [r for r in abc(repo) if r["rank"] is not None]
        scope = _select_unit(rows, ("currency",))
        rows = rows[: max(1, limit // 2)]
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(
            go.Bar(
                x=[r["product_name"] for r in rows],
                y=[_number(r["value"]) for r in rows],
                name="Posted value",
            )
        )
        if limit > 1:
            fig.add_trace(
                go.Scatter(
                    x=[r["product_name"] for r in rows],
                    y=[_number(r["cumulative_contribution"]) for r in rows],
                    name="Cumulative contribution",
                ),
                secondary_y=True,
            )
            fig.update_yaxes(
                tickformat=".0%", title_text="Cumulative contribution", secondary_y=True
            )
        title, x, y = "ABC value Pareto", "Product", scope[0] if scope else "Currency"
    else:
        rows = combine_segments(abc(repo), xyz(repo))
        counts = Counter((r["abc_class"], r.get("xyz_class")) for r in rows)
        if limit < 9:
            raise CatalogValidationError(
                "The ABC-XYZ matrix requires a nine-point chart limit"
            )
        fig.add_heatmap(
            x=CLASSES_XYZ,
            y=CLASSES_ABC,
            z=[[counts[a, b] for b in CLASSES_XYZ] for a in CLASSES_ABC],
        )
        title, x, y = "ABC-XYZ segment counts", "Demand variability", "Value class"
    return encode_figure(fig, title, x, y)
