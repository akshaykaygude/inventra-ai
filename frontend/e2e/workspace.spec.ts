import { expect, test, type Page } from "@playwright/test";
import {
  fixtureClient,
  setRecordPath,
  stockFixtures,
  submit,
} from "./fixtures";
async function login(page: Page) {
  const email = process.env.INVENTRA_E2E_ADMIN_EMAIL;
  const password = process.env.INVENTRA_E2E_ADMIN_PASSWORD;
  if (!email || !password) throw new Error("Configure a fictional E2E Admin");
  await page.goto("/dashboard");
  await expect(
    page.getByRole("heading", { name: "Sign in to Inventra AI" }),
  ).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview Dashboard" }),
  ).toBeVisible();
}
test("real Admin session, dashboard, catalog creation, source, and logout", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.setViewportSize({ width: 1440, height: 960 });
  await login(page);
  await expect(page.getByText("Total products", { exact: true })).toBeVisible();
  await expect(page.getByText("No published sales data")).toBeVisible();
  const screenshots = process.env.INVENTRA_E2E_SCREENSHOTS;
  if (screenshots)
    await page.screenshot({
      path: screenshots + "/dashboard-desktop.png",
      fullPage: true,
    });
  await page.getByRole("link", { name: "Categories", exact: true }).click();
  await page.getByRole("button", { name: "Create record" }).click();
  const name = "Fictional category " + Date.now();
  await page.getByLabel("Name *", { exact: true }).fill(name);
  await page.getByLabel("Confirm this action").check();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Create record" })
    .click();
  await expect(page.getByRole("status")).toContainText("Request completed");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await expect(page.getByRole("cell", { name, exact: true })).toBeVisible();
  await page.getByLabel("Data source").selectOption("synthetic");
  await expect(page.getByText("Operational records only")).toBeVisible();
  await page.locator(".profile:not(.header-inbox) summary").click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to Inventra AI" }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
test("mobile and tablet navigation with real authentication", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 860 });
  await login(page);
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Automation", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Automation", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("WF-001", { exact: true })).toBeVisible();
  const screenshots = process.env.INVENTRA_E2E_SCREENSHOTS;
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Dashboard", exact: true }).click();
  if (screenshots)
    await page.screenshot({
      path: screenshots + "/dashboard-mobile.png",
      fullPage: true,
    });
  await page.setViewportSize({ width: 768, height: 900 });
  await expect(
    page.getByRole("heading", { name: "Overview Dashboard" }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(768);
});

test("stock posting and eligible allocation through the browser", async ({
  page,
}) => {
  await login(page);
  const { product, batch, warehouse, bin } = await stockFixtures(page);
  await page.getByRole("link", { name: "Inventory", exact: true }).click();
  await page.getByRole("link", { name: "Stock transactions" }).click();
  await page.getByRole("button", { name: "Stock in", exact: true }).click();
  await submit(page, "Submit request", {
    "Product id *": product.id,
    "Batch id": batch.id,
    "Storage bin id *": bin.id,
    "Quantity *": "20.000",
    "Reason *": "Fictional browser receipt",
  });
  await page.getByRole("link", { name: "Inventory", exact: true }).click();
  await page
    .getByRole("button", { name: "Allocation preview", exact: true })
    .click();
  await submit(page, "Preview allocation", {
    "Product id *": product.id,
    "Warehouse id *": warehouse.id,
    "Quantity *": "5.000",
  });
  await expect(
    page.getByRole("heading", { name: "Result", exact: true }),
  ).toBeVisible();
  const screenshots = process.env.INVENTRA_E2E_SCREENSHOTS;
  if (screenshots)
    await page.screenshot({
      path: screenshots + "/inventory-allocation.png",
      fullPage: true,
    });
});

test("goods receipt and sales dispatch post against real backend orders", async ({
  page,
}) => {
  await login(page);
  const { post, tag, warehouse, product, batch, bin, address } =
    await stockFixtures(page);
  const supplier = await post("/suppliers", {
    name: "Fictional supplier " + tag,
    code: "S" + tag,
    ...address,
  });
  const mapping = await post("/suppliers/" + supplier.id + "/products", {
    product_id: product.id,
    purchase_price: "12.50",
    lead_time_days: 2,
  });
  const order = await post("/purchase-orders", {
    order_date: "2024-02-29",
    supplier_id: supplier.id,
    warehouse_id: warehouse.id,
  });
  const line = await post("/purchase-orders/" + order.id + "/items", {
    product_id: product.id,
    supplier_product_id: mapping.id,
    ordered_quantity: "20.000",
  });
  await post("/purchase-orders/" + order.id + "/confirm", {
    reason: "Fictional browser test",
  });
  await page
    .getByRole("link", { name: "Purchase orders", exact: true })
    .click();
  await page.getByRole("link", { name: "Goods receipts", exact: true }).click();
  await page.getByRole("button", { name: "Post receipt" }).click();
  await setRecordPath(page, "Order id", order.id);
  await page.getByRole("button", { name: "Create record" }).click();
  await submit(page, "Create record", {
    "Items *": JSON.stringify([
      {
        purchase_order_item_id: line.id,
        received_quantity: "20.000",
        storage_bin_id: bin.id,
        batch_id: batch.id,
      },
    ]),
  });
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  const customer = await post("/customers", {
    name: "Fictional customer " + tag,
    code: "C" + tag,
    customer_type: "INDIVIDUAL",
  });
  const sale = await post("/sales-orders", {
    order_date: "2024-02-29",
    customer_id: customer.id,
    warehouse_id: warehouse.id,
  });
  const salesLine = await post("/sales-orders/" + sale.id + "/items", {
    product_id: product.id,
    ordered_quantity: "5.000",
  });
  await post("/sales-orders/" + sale.id + "/confirm", {
    reason: "Fictional browser test",
  });
  await page.getByRole("link", { name: "Sales orders", exact: true }).click();
  await page
    .getByRole("link", { name: "Sales dispatches", exact: true })
    .click();
  await page.getByRole("button", { name: "Post dispatch" }).click();
  await setRecordPath(page, "Order id", sale.id);
  await page.getByRole("button", { name: "Create record" }).click();
  await submit(page, "Create record", {
    "Items *": JSON.stringify([
      {
        sales_order_item_id: salesLine.id,
        dispatched_quantity: "5.000",
      },
    ]),
  });
});

test("raw document upload and source-scoped keyword retrieval", async ({
  page,
}) => {
  await login(page);
  const post = await fixtureClient(page);
  const kb = await post("/genai/knowledge-bases?source_type=SYNTHETIC", {
    name: "Fictional knowledge " + Date.now(),
  });
  await page.getByLabel("Data source").selectOption("synthetic");
  await page.getByRole("link", { name: "Knowledge base", exact: true }).click();
  await page.getByRole("button", { name: "Documents", exact: true }).click();
  await setRecordPath(page, "Knowledge base id", kb.id);
  await page.getByRole("button", { name: "Create record" }).click();
  await page.getByLabel("Document *", { exact: true }).setInputFiles({
    name: "fictional-handling.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "Fictional instruction. Indigo cartons go on the designated shelf.",
    ),
  });
  await submit(page, "Create record", {});
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Keyword search", exact: true })
    .click();
  await submit(page, "Search", {
    "Knowledge base id *": kb.id,
    "Query *": "indigo cartons",
  });
  await expect(page.locator(".resource-result")).toContainText(
    "Indigo cartons",
  );
});

test("backend automation run and authenticated analytics export", async ({
  page,
}) => {
  await login(page);
  await page.getByRole("link", { name: "Automation", exact: true }).click();
  await page.getByRole("button", { name: /WF-001/ }).click();
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await submit(page, "Run", {});
  await expect(page.getByRole("dialog")).toContainText(/SKIPPED|COMPLETED/);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close dialog" })
    .click();
  await page
    .getByRole("link", { name: "Reports", exact: true })
    .first()
    .click();
  await page.getByRole("button", { name: "Inventory", exact: true }).click();
  const event = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV", exact: true }).click();
  expect((await event).suggestedFilename()).toBe("inventra-report.csv");
});

test("advisory replenishment, approval reminder, decision and resume", async ({
  page,
}) => {
  await login(page);
  const { post, tag, product, warehouse, batch, bin, address } =
    await stockFixtures(page);
  const supplier = await post("/suppliers", {
    name: "Fictional supplier " + tag,
    code: "S" + tag,
    ...address,
  });
  const mapping = await post("/suppliers/" + supplier.id + "/products", {
    product_id: product.id,
    purchase_price: "12.50",
    lead_time_days: 2,
  });
  const order = await post("/purchase-orders", {
    order_date: "2024-02-29",
    supplier_id: supplier.id,
    warehouse_id: warehouse.id,
  });
  await post("/purchase-orders/" + order.id + "/items", {
    product_id: product.id,
    supplier_product_id: mapping.id,
    ordered_quantity: "30.000",
  });
  await post("/purchase-orders/" + order.id + "/confirm", {
    reason: "Fictional browser test",
  });
  await post("/stock-transactions/in", {
    product_id: product.id,
    batch_id: batch.id,
    storage_bin_id: bin.id,
    quantity: "20.000",
    reason: "Fictional browser test",
  });
  await post("/reorder-policies", {
    product_id: product.id,
    warehouse_id: warehouse.id,
    minimum_stock: "10",
    reorder_point: "50",
    maximum_stock: "100",
  });
  await page.getByRole("link", { name: "Agents", exact: true }).click();
  await page.getByRole("button", { name: "Create record" }).click();
  // Replenishment reads warehouse_id, separate from subject.warehouse_id.
  await page
    .getByRole("dialog")
    .getByLabel("Warehouse id", { exact: true })
    .and(page.locator('input[name="warehouse_id"]'))
    .fill(warehouse.id);
  await submit(page, "Create record", {
    "Question *": "Review replenishment",
    Workflow: "replenishment",
    "Entity id": product.id,
  });
  await expect(page.getByRole("dialog")).toContainText("WAITING_FOR_APPROVAL");
  await expect(page.getByRole("dialog")).toContainText("50");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();

  await page.getByRole("link", { name: "Automation", exact: true }).click();
  await page.getByRole("button", { name: /WF-010/ }).click();
  await page.getByRole("button", { name: "Patch", exact: true }).click();
  await submit(page, "Patch", { "Enabled *": "true" });
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await submit(page, "Run", {});
  await expect(page.getByRole("dialog")).toContainText("COMPLETED");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close dialog" })
    .click();
  await page.getByRole("link", { name: "Notifications", exact: true }).click();
  await page
    .getByRole("row", { name: /DELIVERED/ })
    .first()
    .getByRole("button", { name: "Open" })
    .click();
  await page.getByRole("button", { name: "Read", exact: true }).click();
  await submit(page, "Read", {});
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await page.getByRole("button", { name: "Unread", exact: true }).click();
  await submit(page, "Unread", {});
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close dialog" })
    .click();

  await page.getByRole("link", { name: "Approvals", exact: true }).click();
  await page
    .getByRole("row", { name: /pending/i })
    .getByRole("button", { name: "Open" })
    .click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await submit(page, "Approve", {});
  await expect(page.getByRole("dialog")).toContainText("approved");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close dialog" })
    .click();

  await page.getByRole("link", { name: "Agents", exact: true }).click();
  await page
    .getByRole("row", { name: /replenishment/i })
    .getByRole("button", { name: "Open" })
    .click();
  await page.getByRole("button", { name: "Resume", exact: true }).click();
  await submit(page, "Resume", {});
});
