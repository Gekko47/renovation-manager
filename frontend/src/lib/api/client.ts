import { QueryClient } from "@tanstack/react-query";
import createClient from "openapi-fetch";

import type { paths } from "./schema";

export interface ApiErrorBody {
  code: string;
  message: string;
  details: Record<string, string[]>;
  request_id: string;
}

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: Record<string, string[]>;
  readonly requestId: string;

  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.details = body.details ?? {};
    this.requestId = body.request_id ?? "";
  }

  static fromBody(status: number, body: unknown): ApiError {
    const envelope = (body as { error?: Partial<ApiErrorBody> } | null)?.error;
    return new ApiError(status, {
      code: envelope?.code ?? "server_error",
      message: envelope?.message ?? "Request failed.",
      details: envelope?.details ?? {},
      request_id: envelope?.request_id ?? "",
    });
  }
}

export const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});

/** Endpoints whose 401s must NOT trigger the global redirect (ADR 0007). */
export const PUBLIC_401_PATHS = [
  "/api/v1/auth/login/",
  "/api/v1/auth/mfa/verify/",
  "/api/v1/auth/csrf/",
  "/api/v1/auth/password/reset/request/",
  "/api/v1/auth/password/reset/confirm/",
] as const;

export function isPublic401Path(pathname: string): boolean {
  if ((PUBLIC_401_PATHS as readonly string[]).includes(pathname)) return true;
  // Public invitation accept (Phase 2): 401 must surface in the form, not redirect.
  return /^\/api\/v1\/invitations\/[^/]+\/accept\/$/.test(pathname);
}

export function getCsrfTokenFromCookie(cookie: string): string | null {
  for (const part of cookie.split(";")) {
    const [name, ...rest] = part.trim().split("=");
    if (name === "csrftoken") return decodeURIComponent(rest.join("="));
  }
  return null;
}

function csrfToken(): string | null {
  if (typeof document === "undefined") return null;
  return getCsrfTokenFromCookie(document.cookie);
}

export async function authFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const request = new Request(input, init);
  if (!["GET", "HEAD", "OPTIONS"].includes(request.method)) {
    let token = csrfToken();
    if (!token) {
      // Bootstrap the CSRF cookie (e.g. first login POST on a fresh browser).
      try {
        await fetch("/api/v1/auth/csrf/", { credentials: "include" });
        token = csrfToken();
      } catch {
        token = null;
      }
    }
    if (token) request.headers.set("X-CSRFToken", token);
  }
  const response = await fetch(request, { credentials: "include" });
  if (response.status === 401 && typeof window !== "undefined") {
    let pathname = "";
    try {
      pathname = new URL(request.url).pathname;
    } catch {
      pathname = "";
    }
    if (
      !isPublic401Path(pathname) &&
      !window.location.pathname.startsWith("/login") &&
      !window.location.pathname.startsWith("/invite/")
    ) {
      queryClient.clear();
      const next = window.location.pathname + window.location.search;
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- global fetch interceptor outside React
      window.location.assign(`/login?next=${encodeURIComponent(next)}`);
    }
  }
  return response;
}

export const api = createClient<paths>({ baseUrl: "", fetch: authFetch });

export async function unwrap<T>(promise: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await promise;
  if (error !== undefined && error !== null) {
    throw ApiError.fromBody(response.status, error);
  }
  if (!response.ok) {
    throw ApiError.fromBody(response.status, error);
  }
  return data as T;
}

export async function fetchCsrf(): Promise<void> {
  await api.GET("/api/v1/auth/csrf/");
}
