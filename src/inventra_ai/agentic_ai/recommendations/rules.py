"""Evidence-grounded advisory rules."""

from decimal import Decimal

from inventra_ai.agentic_ai.recommendations.integrity import fingerprint
from inventra_ai.agentic_ai.workflows.supplier import compare
from inventra_ai.repositories.supplier_product import FRACTIONAL_UNITS


def order_quantity(eligible, reorder_point, maximum, inbound, minimum, unit):
    if maximum is None:
        return None
    eligible, reorder_point, maximum, inbound, minimum = (
        Decimal(str(value))
        for value in (eligible, reorder_point, maximum, inbound, minimum)
    )
    quantities = (eligible, reorder_point, maximum, inbound, minimum)
    if any(not value.is_finite() or value < 0 for value in quantities):
        return None
    if unit not in FRACTIONAL_UNITS and any(value % 1 for value in quantities):
        return None
    if (
        maximum < reorder_point
        or not minimum
        or eligible > reorder_point
        or eligible + inbound >= maximum
    ):
        return None
    return max(minimum, maximum - eligible - inbound)


def replenishment(request, evidence):
    product = str(request.entity_id)
    warehouse = str(request.warehouse_id)
    sources = {item["tool"]: item for item in evidence}
    if not {"low-stock", "inbound-stock", "supplier-mappings"} <= sources.keys():
        return []
    stock, inbound, mappings = (
        sources[name]["provenance"]["structured"]
        for name in ("low-stock", "inbound-stock", "supplier-mappings")
    )
    if stock["total"] != len(stock["items"]):
        return []
    row = next(
        (
            row
            for row in stock["items"]
            if row["product_id"] == product and row["warehouse_id"] == warehouse
        ),
        None,
    )
    if row is None or len(mappings) != 1:
        return []
    unit = row["unit_of_measure"]
    if any(line["unit_of_measure"] != unit for line in inbound):
        return []
    incoming = sum(
        (Decimal(line["outstanding_quantity"]) for line in inbound), Decimal(0)
    )
    amount = order_quantity(
        row["eligible_quantity"],
        row["reorder_point"],
        row["maximum_stock"],
        incoming,
        mappings[0]["minimum_order_quantity"],
        unit,
    )
    if amount is None:
        return []
    return [
        {
            "type": "replenishment_review",
            "product_id": product,
            "warehouse_id": warehouse,
            "quantity": str(amount),
            "unit": unit,
            "action": "Review advisory order-up-to quantity",
            "priority": "normal",
            "rationale": "Maximum less eligible and confirmed outstanding stock.",
            "limitations": [
                "Customer commitments and forecast adjustments are excluded."
            ],
            "as_of": sources["low-stock"]["provenance"]["as_of"],
            "requires_approval": True,
            "freshness": {
                name: fingerprint(sources[name]["provenance"]["structured"])
                for name in ("low-stock", "inbound-stock", "supplier-mappings")
            },
            "evidence_ids": [
                sources[name]["id"]
                for name in ("low-stock", "inbound-stock", "supplier-mappings")
            ],
        }
    ]


def recommend(request, routes, evidence, config):
    recommendations = []
    if "replenishment" in routes:
        recommendations.extend(replenishment(request, evidence))
    by_tool = {item["tool"]: item for item in evidence}
    mapping = by_tool.get("supplier-mappings")
    performance = by_tool.get("suppliers/performance")
    if "supplier_selection" in routes and mapping:
        rows = mapping["provenance"]["structured"]
        history = performance["provenance"]["structured"] if performance else None
        delivered = (
            history["items"]
            if history and len(history["items"]) == history["total"]
            else []
        )
        if rows:
            recommendations.append(
                {
                    "type": "supplier_selection",
                    "action": "Review active suppliers within each currency",
                    "priority": "normal",
                    "requires_approval": True,
                    "comparison": compare(rows, delivered, config),
                    "freshness": {"supplier-mappings": fingerprint(rows)}
                    | (
                        {"suppliers/performance": fingerprint(history)}
                        if history
                        else {}
                    ),
                    "evidence_ids": [mapping["id"]]
                    + ([performance["id"]] if performance else []),
                }
            )
    expiry = by_tool.get("expiry/calendar")
    if expiry and {"expiry_mitigation", "daily_review"}.intersection(routes):
        provenance = expiry["provenance"]
        report = provenance.get("structured", {})
        rows = report.get("items", [])
        if rows:
            batches = []
            for row in rows:
                state = row.get("expiry_status")
                lifecycle = row.get("lifecycle_status")
                blocked = Decimal(str(row.get("blocked_quantity", 0))) > 0
                if blocked or state == "EXPIRED" or lifecycle not in {None, "ACTIVE"}:
                    action = "Escalate for authorized handling and verify restrictions"
                    priority = "high"
                elif state in {"CRITICAL", "NEAR_EXPIRY"}:
                    action = "Review depletion and run an eligible FEFO preview"
                    priority = "high" if state == "CRITICAL" else "normal"
                else:
                    action, priority = (
                        "Verify batch status and expiry evidence",
                        "normal",
                    )
                batches.append(
                    {
                        "batch_id": row.get("batch_id"),
                        "product_id": row.get("product_id"),
                        "warehouse_id": row.get("warehouse_id"),
                        "expiry_status": state,
                        "lifecycle_status": lifecycle,
                        "action": action,
                        "priority": priority,
                    }
                )
            references = [
                item["id"]
                for item in evidence
                if item["tool"]
                in {"expiry/calendar", "expiry-risk", "demand", "knowledge"}
            ]
            recommendations.append(
                {
                    "type": "expiry_mitigation",
                    "action": "Review batch expiry exposure",
                    "priority": "high"
                    if any(row["priority"] == "high" for row in batches)
                    else "normal",
                    "batches": batches,
                    "as_of": provenance.get("as_of"),
                    "freshness": {"expiry/calendar": fingerprint(report)}
                    if request.source_type == "OPERATIONAL"
                    else {},
                    "evidence_ids": references,
                    "requires_approval": True,
                }
            )
    anomaly = by_tool.get("anomaly")
    if anomaly and {"anomaly_investigation", "daily_review"}.intersection(routes):
        prediction = anomaly["provenance"].get("structured", {})
        if prediction.get("review") is True:
            recommendations.append(
                {
                    "type": "anomaly_investigation",
                    "action": "Inspect flagged movements and adjustments",
                    "priority": "normal",
                    "requires_approval": True,
                    "limitations": ["A model flag is a statistical finding."],
                    "questions": [
                        "Do ledger quantities agree with the documented adjustment?",
                        "Does the movement reference match the transaction history?",
                    ],
                    "evidence_ids": [
                        item["id"]
                        for item in evidence
                        if item["tool"]
                        in {"anomaly", "movement-detail", "stock-movements/summary"}
                    ],
                }
            )
    return recommendations
