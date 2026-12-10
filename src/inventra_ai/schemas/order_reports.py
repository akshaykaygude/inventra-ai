"""Operational reporting responses grouped by currency, product and unit."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel

from inventra_ai.schemas.catalog import Currency, PageMetadata, Unit
from inventra_ai.schemas.inventory import Quantity
from inventra_ai.schemas.orders import Money


class OrderCurrencyTotals(BaseModel):
    currency: Currency
    order_count: int
    ordered_value: Money
    posted_value: Money


class OrderProductTotals(OrderCurrencyTotals):
    product_id: UUID
    unit_of_measure: Unit
    ordered_quantity: Quantity
    posted_quantity: Quantity
    outstanding_quantity: Quantity
    completion_rate: Money


class OrderSummary(PageMetadata):
    currencies: list[OrderCurrencyTotals]
    items: list[OrderProductTotals]


class ProductPerformance(PageMetadata):
    items: list[OrderProductTotals]


class SupplierPerformanceRow(BaseModel):
    supplier_id: UUID
    currency: Currency
    receipt_count: int
    mean_lead_days: Money | None
    receipts_with_expected_date: int
    on_time_receipts: int
    on_time_rate: Money | None


class SupplierPerformance(PageMetadata):
    items: list[SupplierPerformanceRow]


class DailyDemandRow(BaseModel):
    demand_date: date
    product_id: UUID
    unit_of_measure: Unit
    currency: Currency
    order_count: int
    ordered_quantity: Quantity


class DailyDemand(PageMetadata):
    items: list[DailyDemandRow]
