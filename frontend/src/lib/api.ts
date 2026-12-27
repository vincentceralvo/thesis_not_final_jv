import { API_URL } from "./env";
import { supabase } from "./supabase/client";

export type Meta = { page: number; page_size: number; total: number; pages: number };
export type Page<T> = { data: T[]; meta: Meta };

export class ApiError extends Error {
  constructor(message: string, readonly code: string, readonly status: number, readonly details: Record<string, unknown> = {}) {
    super(message);
  }
  /** First message for a form field, if the server rejected it. */
  field(name: string): string | undefined {
    const value = this.details[name];
    const first = Array.isArray(value) ? value[0] : value;
    return typeof first === "string" ? first : undefined;
  }
}

type Options = { method?: string; body?: unknown; params?: object; signal?: AbortSignal };

async function send(path: string, { method = "GET", body, params, signal }: Options = {}): Promise<Response> {
  const { data } = await supabase().auth.getSession();
  const headers: Record<string, string> = {};
  if (data.session) headers.Authorization = `Bearer ${data.session.access_token}`;
  const form = body instanceof FormData;
  if (body !== undefined && !form) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/v1/${path}${query(params)}`, {
      method, headers, signal, body: body === undefined ? undefined : form ? body : JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("We can't reach the server. Check your connection and try again.", "network_error", 0);
  }
  if (!response.ok) {
    const error = (await response.json().catch(() => null))?.error;
    throw new ApiError(error?.message ?? "Something went wrong. Please try again.", error?.code ?? "unknown", response.status, error?.details);
  }
  return response;
}

export function query(params?: object): string {
  const search = new URLSearchParams();
  Object.entries(params ?? {}).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "" || (Array.isArray(value) && !value.length)) return;
    search.set(key, String(value));
  });
  const text = search.toString();
  return text ? `?${text}` : "";
}

/** Call the API and return its `data`. */
export async function api<T>(path: string, options?: Options): Promise<T> {
  const response = await send(path, options);
  return response.status === 204 ? (undefined as T) : (await response.json()).data;
}

/** Call a list endpoint and return its rows with paging information. */
export async function apiPage<T>(path: string, options?: Options): Promise<Page<T>> {
  const { data, meta } = await (await send(path, options)).json();
  return { data, meta };
}

/** Download a file the API generates. */
export async function apiDownload(path: string, options?: Options): Promise<void> {
  const response = await send(path, options);
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1] ?? "download";
  const url = URL.createObjectURL(await response.blob());
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
