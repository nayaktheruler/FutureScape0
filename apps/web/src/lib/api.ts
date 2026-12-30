export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

const TOKEN_KEY = "fs_access_token";
const ORG_KEY = "fs_active_org_id";
const DEFAULT_TIMEOUT_MS = 15000;

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

export function getStoredOrgId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ORG_KEY);
}

export function setStoredOrgId(orgId: string | null) {
  if (typeof window === "undefined") return;
  if (orgId) window.localStorage.setItem(ORG_KEY, orgId);
  else window.localStorage.removeItem(ORG_KEY);
}

export class ApiError extends Error {
  status: number;
  code: string;
  details?: any;

  constructor(status: number, code: string, message: string, details?: any) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit & { idempotencyKey?: string; timeoutMs?: number } = {}
): Promise<T> {
  const token = getStoredToken();
  const orgId = getStoredOrgId();
  const headers = new Headers(options.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (orgId) headers.set("X-Organization-Id", orgId);
  if (options.idempotencyKey) headers.set("Idempotency-Key", options.idempotencyKey);
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const controller = new AbortController();
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      cache: "no-store",
      signal: options.signal ?? controller.signal,
    });
  } catch (err: any) {
    clearTimeout(timer);
    if (err?.name === "AbortError") {
      throw new ApiError(504, "REQUEST_TIMEOUT", `Request timed out after ${Math.round(timeoutMs / 1000)}s.`);
    }
    throw new ApiError(
      0,
      "API_DISCONNECTED",
      "Cannot reach the Futurescape API server. Verify the backend is running."
    );
  } finally {
    clearTimeout(timer);
  }

  if (!res.ok) {
    let code = "REQUEST_FAILED";
    let message = `Request failed (${res.status})`;
    let details: any = undefined;
    try {
      const body = await res.json();
      if (body?.error) {
        code = body.error.code || code;
        message = body.error.message || message;
        details = body.error.details;
        if (code === "VALIDATION_ERROR" && Array.isArray(details) && details.length > 0) {
          const first = details[0];
          const field = Array.isArray(first?.loc) ? first.loc[first.loc.length - 1] : "";
          const reason = first?.msg || message;
          message = field ? `${field}: ${reason}` : reason;
        }
      } else if (body?.detail) {
        message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // keep fallback
    }
    throw new ApiError(res.status, code, message, details);
  }

  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.blob()) as unknown as T;
}

export async function checkBackendHealth(): Promise<{
  status: "Connected" | "Database unavailable" | "Temporarily unavailable";
  databaseStatus?: string;
  redisStatus?: string;
  s3Status?: string;
}> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  try {
    const res = await fetch(`${API_BASE}/api/health`, { cache: "no-store", signal: controller.signal });
    if (!res.ok) return { status: "Temporarily unavailable" };
    const body = await res.json();
    const dbOk = body.database_status === "Connected";
    return {
      status: dbOk ? "Connected" : "Database unavailable",
      databaseStatus: body.database_status,
      redisStatus: body.redis_status,
      s3Status: body.s3_status,
    };
  } catch {
    return { status: "Temporarily unavailable" };
  } finally {
    clearTimeout(timer);
  }
}

export async function downloadExport(path: string, filename: string) {
  const blob = await apiFetch<Blob>(path, { timeoutMs: 30000 });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
