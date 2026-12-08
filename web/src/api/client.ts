// Thin fetch wrapper for the FastAPI backend (/api, proxied by Vite in dev, same-origin in production).
export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** Online demo build (VITE_STATIC=1): answers come from a read-only snapshot (scripts/export_static.py). */
export const STATIC_DEMO = import.meta.env.VITE_STATIC === "1";

/** File name of a saved answer; must match key() in scripts/export_static.py. */
export const staticKey = (p: string) =>
  p.replace(/[^A-Za-z0-9.-]/g, (c) => "_" + c.charCodeAt(0).toString(16).padStart(2, "0"));

async function staticReq<T>(method: string, path: string): Promise<T> {
  if (method !== "GET")
    throw new ApiError(403, "This is the read-only online demo. Run the project locally (vb serve) to start new experiments.");
  const res = await fetch(`/static-api/${staticKey(path)}.json`);
  if (!res.ok) throw new ApiError(404, "Not included in the online demo snapshot.");
  return res.json() as Promise<T>;
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  if (STATIC_DEMO) return staticReq<T>(method, path);
  const res = await fetch(`/api${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(p: string) => req<T>("GET", p),
  post: <T>(p: string, b?: unknown) => req<T>("POST", p, b ?? {}),
  del: <T>(p: string) => req<T>("DELETE", p),
};

export const enc = (s: string) => encodeURIComponent(s);
