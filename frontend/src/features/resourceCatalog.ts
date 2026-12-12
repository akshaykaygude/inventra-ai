export interface Resource {
  label: string;
  endpoint: string;
  columns?: string[];
  actions?: string[];
  related?: string[];
}
export interface Section {
  title: string;
  description: string;
  tabs: Resource[];
}
const resource = (
  label: string,
  endpoint: string,
  columns?: string[],
  actions?: string[],
  related?: string[],
): Resource => ({ label, endpoint, columns, actions, related });
const manage = ["patch", "activate", "deactivate"];
const lifecycle = ["patch", "confirm", "cancel", "close"];
export const sections: Record<string, Section> = {
  products: {
    title: "Products",
    description: "Manage your item catalog, pricing, and product lifecycle.",
    tabs: [
      resource(
        "Product catalog",
        "/products",
        ["name", "sku", "barcode", "unit_of_measure", "currency", "is_active"],
        manage,
        ["batches", "suppliers"],
      ),
      resource("Find by SKU", "/products/sku/{sku}"),
      resource("Find by barcode", "/products/barcode/{barcode}"),
    ],
  },
  categories: {
    title: "Categories",
    description: "Organize products across the catalog.",
    tabs: [
      resource(
        "Categories",
        "/categories",
        ["name", "description", "is_active"],
        manage,
      ),
    ],
  },
  warehouses: {
    title: "Warehouses",
    description: "Manage warehouses, storage zones, and bins.",
    tabs: [
      resource(
        "Warehouse directory",
        "/warehouses",
        ["name", "code", "city", "state", "is_active"],
        manage,
        ["zones"],
      ),
      resource(
        "Storage zones",
        "/warehouses/{warehouse_id}/zones",
        undefined,
        manage,
        ["bins"],
      ),
      resource(
        "Storage bins",
        "/storage-zones/{zone_id}/bins",
        undefined,
        manage,
      ),
    ],
  },
  suppliers: {
    title: "Suppliers",
    description: "Manage supplier records, contacts, and product mappings.",
    tabs: [
      resource(
        "Supplier directory",
        "/suppliers",
        ["name", "code", "email", "payment_terms", "is_active"],
        manage,
        ["contacts", "products"],
      ),
      resource(
        "Supplier contacts",
        "/suppliers/{supplier_id}/contacts",
        undefined,
        [...manage, "set-primary"],
      ),
      resource(
        "Product mappings",
        "/suppliers/{supplier_id}/products",
        undefined,
        [...manage, "set-preferred"],
      ),
    ],
  },
  batches: {
    title: "Batches & expiry",
    description: "Review batch lifecycle and registered expiry dates.",
    tabs: [
      resource(
        "Batches",
        "/batches",
        [
          "batch_number",
          "product_id",
          "expiry_date",
          "expiry_status",
          "lifecycle_status",
        ],
        [
          "patch",
          "quarantine",
          "release",
          "recall",
          "archive",
          "correct-expiry",
        ],
        ["events"],
      ),
      resource("Register batch", "/products/{product_id}/batches"),
      resource("FEFO batches", "/products/{product_id}/batches/fefo"),
    ],
  },
  expiry: {
    title: "Expiry review",
    description: "Review expiration risk and existing policy thresholds.",
    tabs: [
      resource("Summary", "/expiry/summary"),
      resource("Expired", "/expiry/expired"),
      resource("Critical", "/expiry/critical"),
      resource("Near expiry", "/expiry/near-expiry"),
      resource("Default policy", "/expiry/policy", undefined, ["put"]),
      resource(
        "Product policy",
        "/products/{product_id}/expiry-policy",
        undefined,
        ["put", "delete"],
      ),
    ],
  },
  inventory: {
    title: "Inventory",
    description:
      "Review physical and eligible inventory and preview allocation.",
    tabs: [
      resource("Balances", "/inventory/balances", [
        "product_id",
        "warehouse_id",
        "batch_id",
        "quantity_on_hand",
        "eligible_quantity",
      ]),
      resource("Low stock", "/inventory/low-stock"),
      resource("Expiry exposure", "/inventory/expiry-exposure"),
      resource("Allocation preview", "/inventory/allocation-preview"),
      resource("By warehouse", "/inventory/warehouses/{warehouse_id}"),
      resource("By product", "/inventory/products/{product_id}"),
    ],
  },
  "inventory/transactions": {
    title: "Stock transactions",
    description:
      "Post explicit inventory changes and inspect their audit history.",
    tabs: [
      resource("History", "/stock-transactions", undefined, undefined, [
        "movements",
      ]),
      ...["in", "out", "transfer", "adjustment"].map((x) =>
        resource("Stock " + x, "/stock-transactions/" + x),
      ),
    ],
  },
  "inventory/reorder-policies": {
    title: "Reorder policies",
    description: "Configure thresholds by product and warehouse.",
    tabs: [
      resource("Reorder policies", "/reorder-policies", undefined, manage),
    ],
  },
  "purchase-orders": {
    title: "Purchase orders",
    description: "Manage purchase drafts, order status, and goods receipts.",
    tabs: [
      resource(
        "Orders",
        "/purchase-orders",
        [
          "order_number",
          "supplier_id",
          "warehouse_id",
          "expected_delivery_date",
          "currency",
          "status",
        ],
        lifecycle,
        ["items", "receipts", "events"],
      ),
      resource("Receipts", "/goods-receipts"),
      resource("Procurement summary", "/reports/procurement/summary"),
    ],
  },
  "goods-receipts": {
    title: "Goods receipts",
    description: "Review posted receipts and received quantities.",
    tabs: [
      resource("Receipts", "/goods-receipts"),
      resource("Post receipt", "/purchase-orders/{order_id}/receipts"),
    ],
  },
  "sales-orders": {
    title: "Sales orders",
    description: "Manage sales drafts, allocation, and dispatches.",
    tabs: [
      resource(
        "Orders",
        "/sales-orders",
        ["order_number", "customer_id", "warehouse_id", "currency", "status"],
        lifecycle,
        ["items", "dispatches", "events"],
      ),
      resource("Dispatches", "/sales-dispatches"),
      resource("Sales summary", "/reports/sales/summary"),
    ],
  },
  "sales-dispatches": {
    title: "Sales dispatches",
    description: "Review dispatched quantities and posting history.",
    tabs: [
      resource("Dispatches", "/sales-dispatches"),
      resource("Post dispatch", "/sales-orders/{order_id}/dispatches"),
    ],
  },
  customers: {
    title: "Customers",
    description: "Maintain business customer records.",
    tabs: [resource("Directory", "/customers", undefined, manage)],
  },
  "data-engineering": {
    title: "Data engineering",
    description: "Inspect publications, pipeline executions and data quality.",
    tabs: [
      resource(
        "Pipeline runs",
        "/data-engineering/runs",
        undefined,
        undefined,
        ["quality"],
      ),
      resource("Datasets", "/data-engineering/datasets"),
      resource("Pipeline catalog", "/data-engineering/pipelines"),
      resource("Summary", "/data-engineering/summary"),
    ],
  },
  analytics: {
    title: "Business analytics",
    description:
      "Explore source-scoped performance, reporting periods, and freshness.",
    tabs: [
      ...[
        ["Sales", "sales/summary"],
        ["Inventory", "inventory/summary"],
        ["Procurement", "procurement/summary"],
        ["Suppliers", "suppliers/performance"],
        ["Warehouses", "warehouses/performance"],
        ["Movements", "stock-movements/summary"],
        ["Expiry", "expiry/calendar"],
        ["Stockouts", "inventory/stockouts"],
        ["Slow moving", "inventory/slow-moving"],
        ["Dead stock", "inventory/dead-stock"],
        ["ABC", "segmentation/abc"],
        ["XYZ", "segmentation/xyz"],
        ["ABC–XYZ", "segmentation/abc-xyz"],
        ["Statistics", "statistics"],
        ["EDA", "eda/{dataset_id}"],
        ["Chart data", "charts/{chart_type}"],
      ].map(([l, p]) => resource(l, "/analytics/" + p)),
    ],
  },
  ml: {
    title: "Machine learning",
    description:
      "Inspect model provenance and request scoped predictions from eligible models.",
    tabs: [
      resource(
        "Models",
        "/ml/models",
        undefined,
        ["activate", "retire"],
        ["metrics", "importance", "versions"],
      ),
      resource("Training runs", "/ml/training-runs"),
      resource("Prediction history", "/ml/predictions"),
      resource("Monitoring", "/ml/monitoring/summary"),
      ...["demand", "expiry-risk", "supplier-delay", "anomaly", "batch"].map(
        (x) => resource("Predict " + x, "/ml/predict/" + x),
      ),
    ],
  },
  "deep-learning": {
    title: "Deep learning",
    description:
      "Explore neural architectures, registry entries and explainability.",
    tabs: [
      resource("Neural models", "/deep-learning/models", undefined, undefined, [
        "training-history",
        "explainability",
      ]),
      resource("Architectures", "/deep-learning/architectures"),
      resource("Monitoring", "/deep-learning/monitoring"),
      resource("Comparison", "/deep-learning/model-comparison"),
    ],
  },
  "ai-assistant": {
    title: "AI assistant",
    description:
      "Ask an inventory question with source-scoped evidence. External LLM inference remains unverified.",
    tabs: [
      resource("Ask assistant", "/genai/assistant/chat"),
      resource(
        "Conversations",
        "/genai/conversations",
        undefined,
        ["patch", "archive"],
        ["messages"],
      ),
      resource("Providers", "/genai/providers"),
    ],
  },
  "knowledge-base": {
    title: "Knowledge base",
    description: "Manage scoped documents and inspect retrieval evidence.",
    tabs: [
      resource(
        "Knowledge bases",
        "/genai/knowledge-bases",
        undefined,
        ["patch"],
        ["documents"],
      ),
      resource(
        "Documents",
        "/genai/knowledge-bases/{knowledge_base_id}/documents",
        undefined,
        ["reindex", "archive"],
        ["versions"],
      ),
      ...["semantic", "keyword", "hybrid"].map((x) =>
        resource(x + " search", "/genai/search/" + x),
      ),
    ],
  },
  agents: {
    title: "Agent workspace",
    description:
      "Run advisory LangGraph workflows and inspect recorded execution evidence.",
    tabs: [
      resource(
        "Agent runs",
        "/agents/runs",
        undefined,
        ["resume", "cancel"],
        ["tasks", "events", "tool-calls"],
      ),
      resource("Recommendations", "/agents/recommendations"),
      resource("Specialists", "/agents"),
      resource("Workflow catalog", "/agents/workflows"),
    ],
  },
  approvals: {
    title: "Human approvals",
    description:
      "Review advisory recommendations. Approval does not post stock or purchase orders.",
    tabs: [
      resource(
        "Approval requests",
        "/agents/approvals",
        ["status", "version", "checksum", "expires_at", "run_id"],
        ["approve", "reject", "request-revision"],
      ),
      resource("Recommendations", "/agents/recommendations"),
    ],
  },
  automation: {
    title: "Automation",
    description:
      "Manage backend workflows and inspect actual executions. n8n runtime verification remains open in issue #37.",
    tabs: [
      resource(
        "Workflows",
        "/automation/workflows",
        ["identifier", "name", "version", "schedule", "enabled"],
        ["patch", "run"],
      ),
      resource("Runs", "/automation/runs", undefined, ["retry"], ["events"]),
      resource("Alerts", "/automation/alerts", undefined, ["acknowledge"]),
      resource("Monitoring", "/automation/monitoring/summary"),
    ],
  },
  notifications: {
    title: "Notifications",
    description: "Review alerts and manage your Admin inbox.",
    tabs: [
      resource(
        "Inbox",
        "/automation/notifications",
        ["severity", "status", "created_at", "read_at", "alert_id"],
        ["read", "unread"],
      ),
      resource("Alert history", "/automation/alerts", undefined, [
        "acknowledge",
      ]),
      resource(
        "Preferences",
        "/automation/notification-preferences",
        undefined,
        ["patch"],
      ),
    ],
  },
  reports: {
    title: "Reports",
    description:
      "Download authenticated report snapshots for the selected source.",
    tabs: [
      resource("Automation reports", "/automation/reports", [
        "kind",
        "checksum",
        "source",
        "created_at",
      ]),
      ...[
        "executive",
        "sales",
        "inventory",
        "expiry",
        "supplier",
        "procurement",
        "abc-xyz",
        "slow-moving",
        "dead-stock",
      ].map((x) => resource(x, "/analytics/reports/" + x + "/export")),
    ],
  },
  settings: {
    title: "Settings",
    description:
      "Review your Admin profile, system readiness, and account preferences.",
    tabs: [
      resource("Admin profile", "/auth/me"),
      resource("Backend readiness", "/health/ready"),
      resource("Provider availability", "/genai/providers"),
      resource(
        "Notification preferences",
        "/automation/notification-preferences",
        undefined,
        ["patch"],
      ),
    ],
  },
};
