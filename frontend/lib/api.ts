import { API_BASE } from "@/lib/config";

const API_KEY = process.env.NEXT_PUBLIC_API_KEY || "";

function headers(extra: Record<string, string> = {}): Record<string, string> {
  const h: Record<string, string> = { ...extra };
  if (API_KEY) h["X-API-Key"] = API_KEY;
  return h;
}

export async function apiGet(path: string, signal?: AbortSignal): Promise<Response> {
  return fetch(`${API_BASE}${path}`, { headers: headers(), signal });
}

export async function apiPost(path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
  return fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
    signal,
  });
}

export async function apiHealth(signal?: AbortSignal): Promise<Response> {
  const base = API_BASE.replace("/api", "");
  return fetch(`${base}/health`, { signal });
}
