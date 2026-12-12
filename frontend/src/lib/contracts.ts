import { z } from "zod";
import operations from "./operations.json";
import type { Row, Source } from "./api";

export interface Field {
  name: string;
  kind: string;
  required: boolean;
  values?: string[];
  children?: Field[];
}
export interface Operation {
  fields: Field[];
  query: Field[];
  path: Field[];
  rawUpload: boolean;
  idempotent: boolean;
}
const contracts = operations as Record<string, Record<string, Operation>>;
export function getOperation(path: string, method = "get") {
  const exact = contracts[path]?.[method];
  if (exact) return exact;
  const parts = path.split("/");
  const matching = Object.keys(contracts).find((key) => {
    const candidate = key.split("/");
    return (
      candidate.length === parts.length &&
      candidate.every(
        (value, index) => value === parts[index] || value.startsWith("{"),
      )
    );
  });
  return matching ? contracts[matching]?.[method] : undefined;
}
export function namedFields(path: string) {
  return [...path.matchAll(/\{([^}]+)\}/g)].map((match) => match[1]);
}
export function expand(path: string, values: Record<string, string>) {
  const keys = namedFields(path);
  if (keys.some((key) => !values[key]?.trim())) return undefined;
  return path.replace(/\{([^}]+)\}/g, (_, key: string) =>
    encodeURIComponent(values[key].trim()),
  );
}
export function label(key: string) {
  const name = key.replaceAll("_", " ").replaceAll("-", " ");
  return name.charAt(0).toUpperCase() + name.slice(1);
}
export function paramsFor(
  op: Operation | undefined,
  source: Source,
  values: Record<string, string>,
  page: number,
): Row {
  const params: Row = {};
  for (const field of op?.query ?? []) {
    const name = field.name;
    if (name === "source") params[name] = source;
    else if (name === "source_type") params[name] = source.toUpperCase();
    else if (name === "page_size" || name === "limit") params[name] = 25;
    else if (name === "page") params[name] = page;
    else if (name === "offset") params[name] = (page - 1) * 25;
    else if (values[name]) params[name] = values[name];
  }
  return params;
}
export function fieldValue(field: Field, input: unknown): unknown {
  if (input === "" || input === undefined || input === null) {
    if (field.required) throw new Error("Required");
    return undefined;
  }
  if (field.kind === "binary") {
    if (
      !(input instanceof File) ||
      input.size === 0 ||
      input.size > 10 * 1024 * 1024 ||
      !/\.(pdf|docx|txt|md)$/i.test(input.name)
    )
      throw new Error("Choose a supported file up to 10 MB");
    return input;
  }
  if (field.kind === "object" && field.children && typeof input === "object") {
    const nested = Object.fromEntries(
      field.children
        .map((child) => [child.name, (input as Row)[child.name]])
        .filter(([, value]) => value !== "" && value !== undefined),
    );
    if (!Object.keys(nested).length && !field.required) return undefined;
    return Object.fromEntries(
      field.children.flatMap((child) => {
        const value = fieldValue(child, nested[child.name]);
        return value === undefined ? [] : [[child.name, value]];
      }),
    );
  }
  const value = String(input);
  if (field.values && !field.values.includes(value))
    throw new Error("Select a valid option");
  if (field.kind === "object" || field.kind === "array") {
    const parsed: unknown = JSON.parse(value);
    if (
      field.kind === "array"
        ? !Array.isArray(parsed)
        : parsed === null || typeof parsed !== "object" || Array.isArray(parsed)
    )
      throw new Error("Enter valid structured JSON");
    return parsed;
  }
  if (field.kind === "integer") {
    if (!/^-?\d+$/.test(value) || !Number.isSafeInteger(Number(value)))
      throw new Error("Enter a whole number");
    return Number(value);
  }
  if (field.kind === "number" || field.kind === "decimal") {
    if (!/^-?\d+(\.\d+)?$/.test(value))
      throw new Error("Enter a decimal number");
    return field.kind === "number" ? Number(value) : value;
  }
  if (field.kind === "boolean") return value === "true";
  if (field.kind === "uuid" && !z.uuid().safeParse(value).success)
    throw new Error("Enter a UUID");
  if (field.kind === "date" && !z.iso.date().safeParse(value).success)
    throw new Error("Enter a valid date");
  return value;
}
export function detailPattern(path: string): string | undefined {
  const aliases: Record<string, string> = {
    "/warehouses/{warehouse_id}/zones": "/storage-zones",
    "/storage-zones/{zone_id}/bins": "/storage-bins",
    "/suppliers/{supplier_id}/contacts": "/supplier-contacts",
    "/suppliers/{supplier_id}/products": "/supplier-products",
    "/products/{product_id}/batches": "/batches",
    "/genai/knowledge-bases/{knowledge_base_id}/documents": "/genai/documents",
  };
  if (path === "/automation/notifications") return path + "/{notification_id}";
  const base = aliases[path] ?? path;
  return Object.keys(contracts).find(
    (key) =>
      key.startsWith(base + "/{") &&
      key.endsWith("}") &&
      key.slice(base.length + 1).split("/").length === 1 &&
      getOperation(key),
  );
}
