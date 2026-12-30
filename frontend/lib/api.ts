import { STATIC } from "./site";

/** Browser-side calls. They go to this site, which forwards them to the API. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export async function api<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, ...rest } = init ?? {};
  if (STATIC) return (await import("./static-api")).staticApi(path, rest.method ?? "GET", (json ?? {}) as Record<string, unknown>).catch((e) => { throw e instanceof ApiError ? e : new ApiError("offline", 0); }) as Promise<T>;
  let r: Response;
  try {
    r = await fetch(`/api/v1${path}`, {
      ...rest,
      headers: { ...(json !== undefined && { "Content-Type": "application/json" }), ...rest.headers },
      body: json !== undefined ? JSON.stringify(json) : rest.body,
    });
  } catch {
    throw new ApiError("offline", 0);
  }
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(typeof body?.detail === "string" ? body.detail : "request failed", r.status);
  return body as T;
}
