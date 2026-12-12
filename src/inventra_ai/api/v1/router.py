"""Routes for version 1 of the API."""

from fastapi import APIRouter

from inventra_ai.api.v1.agents import router as agents_router
from inventra_ai.api.v1.analytics import router as analytics_router
from inventra_ai.api.v1.auth import router as auth_router
from inventra_ai.api.v1.automation import router as automation_router
from inventra_ai.api.v1.batches import router as batches_router
from inventra_ai.api.v1.categories import router as categories_router
from inventra_ai.api.v1.customers import router as customers_router
from inventra_ai.api.v1.data_engineering import router as data_engineering_router
from inventra_ai.api.v1.deep_learning import router as deep_learning_router
from inventra_ai.api.v1.expiry import router as expiry_router
from inventra_ai.api.v1.genai import router as genai_router
from inventra_ai.api.v1.health import router as health_router
from inventra_ai.api.v1.inventory import router as inventory_router
from inventra_ai.api.v1.ml import router as ml_router
from inventra_ai.api.v1.order_reports import router as order_reports_router
from inventra_ai.api.v1.products import router as products_router
from inventra_ai.api.v1.purchase_orders import router as purchase_orders_router
from inventra_ai.api.v1.reorder_policies import router as reorder_policies_router
from inventra_ai.api.v1.sales_orders import router as sales_orders_router
from inventra_ai.api.v1.stock_transactions import router as stock_transactions_router
from inventra_ai.api.v1.storage_bins import router as storage_bins_router
from inventra_ai.api.v1.storage_zones import router as storage_zones_router
from inventra_ai.api.v1.supplier_contacts import router as supplier_contacts_router
from inventra_ai.api.v1.supplier_products import router as supplier_products_router
from inventra_ai.api.v1.suppliers import router as suppliers_router
from inventra_ai.api.v1.warehouses import router as warehouses_router

router = APIRouter()
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(categories_router)
router.include_router(products_router)
router.include_router(warehouses_router)
router.include_router(storage_zones_router)
router.include_router(storage_bins_router)
router.include_router(suppliers_router)
router.include_router(supplier_contacts_router)
router.include_router(supplier_products_router)
router.include_router(batches_router)
router.include_router(expiry_router)
router.include_router(inventory_router)
router.include_router(stock_transactions_router)
router.include_router(reorder_policies_router)
router.include_router(customers_router)
router.include_router(purchase_orders_router)
router.include_router(sales_orders_router)
router.include_router(order_reports_router)
router.include_router(data_engineering_router)
router.include_router(analytics_router)
router.include_router(ml_router)
router.include_router(deep_learning_router)
router.include_router(genai_router)
router.include_router(agents_router)
router.include_router(automation_router)
