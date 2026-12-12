// @vitest-environment jsdom
import { describe, expect, test } from "vitest";
import { message } from "../lib/api";
import { expand, fieldValue, getOperation, paramsFor } from "../lib/contracts";

describe("the backend contract", () => {
  test("encodes path components and holds requests missing identifiers", () => {
    expect(expand("/products/sku/{sku}", { sku: "00A/B" })).toBe(
      "/products/sku/00A%2FB",
    );
    expect(expand("/batches/{batch_id}", {})).toBeUndefined();
  });
  test("keeps scope representations separate", () => {
    expect(
      paramsFor(getOperation("/analytics/dashboard"), "synthetic", {}, 1)
        .source_type,
    ).toBe("SYNTHETIC");
    expect(
      paramsFor(getOperation("/automation/runs"), "operational", {}, 1).source,
    ).toBe("operational");
  });
  test("preserves exact decimal values and identifiers", () => {
    expect(
      fieldValue(
        { name: "quantity", kind: "decimal", required: true },
        "999999999999.123",
      ),
    ).toBe("999999999999.123");
    expect(
      fieldValue({ name: "barcode", kind: "string", required: true }, "000001"),
    ).toBe("000001");
    expect(() =>
      fieldValue({ name: "date", kind: "date", required: true }, "2026-19-01"),
    ).toThrow();
  });
  test("normalizes errors without exposing response internals", () => {
    expect(
      message({
        isAxiosError: true,
        response: { status: 500, data: { detail: "postgres-password" } },
      }),
    ).toBe("The server could not complete this request.");
  });
});
