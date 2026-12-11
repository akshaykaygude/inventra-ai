"""Comparable supplier scoring with explicit historical coverage."""

from decimal import Decimal


def compare(mappings, performance, config):
    history = {(row["supplier_id"], row["currency"]): row for row in performance}
    best_prices = {}
    for row in mappings:
        currency = row["currency"]
        price = Decimal(row["purchase_price"])
        best_prices[currency] = min(best_prices.get(currency, price), price)
    results = []
    for row in mappings:
        currency = row["currency"]
        historical = history.get((row["supplier_id"], currency), {})
        on_time = historical.get("on_time_rate")
        count = historical.get("receipts_with_expected_date", 0)
        qualified = on_time is not None and count >= config.supplier_min_receipts
        price = Decimal(row["purchase_price"])
        minimum = best_prices[currency]
        price_score = minimum / price if price else Decimal(1)
        reliability = Decimal(on_time) / 100 if qualified else None
        lead = historical.get("mean_lead_days")
        lead_score = (
            Decimal(1) / (1 + max(Decimal(lead), Decimal(0)))
            if qualified and lead is not None
            else None
        )
        total = None
        if reliability is not None and lead_score is not None:
            delivery_weight = Decimal(str(config.supplier_delivery_weight))
            lead_weight = Decimal(str(config.supplier_lead_weight))
            total = (
                (1 - delivery_weight - lead_weight) * price_score
                + delivery_weight * reliability
                + lead_weight * lead_score
            )
        results.append(
            {
                "supplier_id": row["supplier_id"],
                "currency": currency,
                "unit_price": str(price),
                "minimum_order_quantity": row["minimum_order_quantity"],
                "mapping_lead_days": row["lead_time_days"],
                "historical_lead_days": lead,
                "dated_receipts": count,
                "historical_on_time_rate": on_time,
                "price_score": str(price_score),
                "delivery_score": (
                    str(reliability) if reliability is not None else None
                ),
                "lead_score": str(lead_score) if lead_score is not None else None,
                "score": str(total) if total is not None else None,
                "limitations": []
                if total is not None
                else ["Insufficient delivery history"],
            }
        )
    return sorted(
        results,
        key=lambda row: (
            row["currency"],
            row["score"] is None,
            -Decimal(row["score"] or 0),
            row["supplier_id"],
        ),
    )
