import {
  Activity,
  Bell,
  Boxes,
  BrainCircuit,
  ChartNoAxesCombined,
  ClipboardCheck,
  Database,
  FileChartColumn,
  Layers3,
  LayoutDashboard,
  Package,
  Settings,
  ShoppingBag,
  Sparkles,
  Timer,
  Truck,
  Users,
  Warehouse,
  Workflow,
} from "lucide-react";

export const groups = [
  {
    label: "OVERVIEW",
    items: [{ title: "Dashboard", path: "dashboard", icon: LayoutDashboard }],
  },
  {
    label: "INVENTORY OPERATIONS",
    items: [
      { title: "Products", path: "products", icon: Package },
      { title: "Categories", path: "categories", icon: Layers3 },
      { title: "Warehouses", path: "warehouses", icon: Warehouse },
      { title: "Inventory", path: "inventory", icon: Boxes },
      { title: "Batches & expiry", path: "batches", icon: Timer },
    ],
  },
  {
    label: "PROCUREMENT & SALES",
    items: [
      { title: "Suppliers", path: "suppliers", icon: Truck },
      { title: "Purchase orders", path: "purchase-orders", icon: ShoppingBag },
      {
        title: "Sales orders",
        path: "sales-orders",
        icon: ChartNoAxesCombined,
      },
      { title: "Customers", path: "customers", icon: Users },
    ],
  },
  {
    label: "DATA & INTELLIGENCE",
    items: [
      { title: "Analytics", path: "analytics", icon: ChartNoAxesCombined },
      { title: "Data engineering", path: "data-engineering", icon: Database },
      { title: "Machine learning", path: "ml", icon: BrainCircuit },
      { title: "Deep learning", path: "deep-learning", icon: Activity },
      { title: "AI assistant", path: "ai-assistant", icon: Sparkles },
      { title: "Knowledge base", path: "knowledge-base", icon: Layers3 },
      { title: "Agents", path: "agents", icon: Workflow },
    ],
  },
  {
    label: "AUTOMATION & APPROVALS",
    items: [
      { title: "Approvals", path: "approvals", icon: ClipboardCheck },
      { title: "Automation", path: "automation", icon: Workflow },
      { title: "Notifications", path: "notifications", icon: Bell },
      { title: "Reports", path: "reports", icon: FileChartColumn },
      { title: "Settings", path: "settings", icon: Settings },
    ],
  },
];
export const links = {
  expiry: "Expiry review",
  "inventory/transactions": "Stock transactions",
  "inventory/reorder-policies": "Reorder policies",
  "goods-receipts": "Goods receipts",
  "sales-dispatches": "Sales dispatches",
};
