import { expect, type Page } from "@playwright/test";

interface RecordId {
  id: string;
}
export async function fixtureClient(page: Page) {
  const credentials = await page.request.post("/api/v1/auth/login", {
    form: {
      username: process.env.INVENTRA_E2E_ADMIN_EMAIL!,
      password: process.env.INVENTRA_E2E_ADMIN_PASSWORD!,
    },
  });
  expect(credentials.ok()).toBeTruthy();
  const { access_token } = (await credentials.json()) as {
    access_token: string;
  };
  return async <T = RecordId>(path: string, data: unknown) => {
    const response = await page.request.post("/api/v1" + path, {
      data,
      headers: {
        Authorization: "Bearer " + access_token,
        "Idempotency-Key": crypto.randomUUID(),
      },
    });
    expect(
      response.ok(),
      path + " fixture status " + response.status(),
    ).toBeTruthy();
    return (await response.json()) as T;
  };
}
export async function stockFixtures(page: Page) {
  const post = await fixtureClient(page);
  const tag = Date.now().toString().slice(-7);
  const category = await post("/categories", {
    name: "Fictional catalog " + tag,
  });
  const address = { address_line_1: "1 Example Road", city: "Pune" };
  const warehouse = await post("/warehouses", {
    name: "Fictional warehouse " + tag,
    code: "W" + tag,
    ...address,
  });
  const zone = await post("/warehouses/" + warehouse.id + "/zones", {
    name: "Fictional zone",
    code: "Z" + tag,
    storage_type: "GENERAL",
  });
  const bin = await post("/storage-zones/" + zone.id + "/bins", {
    name: "Fictional bin",
    code: "B" + tag,
  });
  const product = await post("/products", {
    category_id: category.id,
    name: "Fictional carton " + tag,
    sku: "F" + tag,
    unit_of_measure: "each",
    cost_price: "12.50",
    selling_price: "24.99",
    requires_expiry_tracking: true,
  });
  const batch = await post("/products/" + product.id + "/batches", {
    batch_number: "LOT" + tag,
    expiry_date: "2099-01-01",
  });
  return { post, tag, warehouse, zone, bin, product, batch, address };
}
export async function submit(
  page: Page,
  title: string,
  values: Record<string, string>,
) {
  const modal = page.getByRole("dialog");
  const scope = (await modal.count()) ? modal : page.locator(".operation-form");
  for (const [key, value] of Object.entries(values)) {
    const input = scope.getByLabel(key, { exact: true });
    const tag = await input.evaluate((element) => element.tagName);
    if (tag === "SELECT") await input.selectOption(value);
    else await input.fill(value);
  }
  const consent = scope.getByLabel("Confirm this action");
  if (await consent.count()) await consent.check();
  await scope.getByRole("button", { name: title, exact: true }).click();
  await expect(scope.getByRole("status")).toContainText("Request completed");
}
export async function setRecordPath(page: Page, field: string, id: string) {
  await page.getByLabel(field, { exact: true }).fill(id);
  await page.getByRole("button", { name: "Open view" }).click();
}
