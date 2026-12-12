import axios from "axios";
import { z } from "zod";

export type Source = "operational" | "synthetic";
export type Row = Record<string, unknown>;

const base = new URL(
  import.meta.env.VITE_API_BASE || "/api/v1",
  window.location.origin,
);
if (base.origin !== window.location.origin)
  throw new Error("A same-origin API URL is required");
let token: string | undefined;
let expired = () => {};
export const setSession = (value?: string) => {
  token = value;
};
export const onExpired = (callback: () => void) => {
  expired = callback;
};

export const api = axios.create({
  baseURL: base.pathname,
  timeout: 60_000,
  allowAbsoluteUrls: false,
});
api.interceptors.request.use((config) => {
  if (token) config.headers.Authorization = "Bearer " + token;
  return config;
});
api.interceptors.response.use(undefined, (error: unknown) => {
  if (
    axios.isAxiosError(error) &&
    error.response?.status === 401 &&
    error.config?.headers.Authorization === "Bearer " + token &&
    token
  )
    expired();
  return Promise.reject(error);
});

export const admin = z.object({
  id: z.uuid(),
  email: z.email(),
  full_name: z.string(),
  is_active: z.boolean(),
});
export type Admin = z.infer<typeof admin>;
export async function signIn(email: string, password: string) {
  const response = await api.post(
    "/auth/login",
    new URLSearchParams({ username: email, password }),
  );
  setSession(
    z.object({ access_token: z.string().min(1) }).parse(response.data)
      .access_token,
  );
  try {
    return admin.parse((await api.get("/auth/me")).data);
  } catch (error) {
    setSession();
    throw error;
  }
}
export function message(error: unknown) {
  if (!axios.isAxiosError(error))
    return "The response could not be read. Try again.";
  const status = error.response?.status;
  const detail: unknown = error.response?.data?.detail;
  if ((status === 409 || status === 422) && typeof detail === "string")
    return detail.slice(0, 400);
  const descriptions: Record<number, string> = {
    400: "The request could not be processed.",
    401: "Sign in with valid Admin credentials.",
    403: "This account does not have access to that action.",
    404: "The requested record could not be found.",
    409: "The record changed or has a dependency. Refresh and try again.",
    422: "Check the submitted fields.",
    429: "Too many requests. Wait before trying again.",
    503: "The service is temporarily unavailable.",
  };
  return status
    ? descriptions[status] || "The server could not complete this request."
    : error.code === "ECONNABORTED"
      ? "The request timed out. Check history before submitting a new operation."
      : "Could not connect to the backend.";
}
export function row(value: unknown): Row {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Row)
    : {};
}
export function rows(value: unknown): Row[] {
  return Array.isArray(value) ? value.map(row) : [];
}
export function scalar(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}
export async function download(path: string, params: Row, name: string) {
  const response = await api.get<Blob>(path, { params, responseType: "blob" });
  const url = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = name.replace(/[^a-zA-Z0-9_.-]/g, "_");
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
