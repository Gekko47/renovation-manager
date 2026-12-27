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

/**
 * Whether a 401 from `pathname` should trigger the global login redirect.
 * The root route is the U2 client-side auth-aware redirect: its `useMe` 401
 * is handled by HomeRedirect (which navigates to `/login` without a `next`
 * pointing back at `/`). Login/invite are public forms; public 401 endpoints
 * surface in their own UI.
 */
export function shouldRedirectOn401(
  pathname: string,
  currentPathname: string,
): boolean {
  return (
    !isPublic401Path(pathname) &&
    currentPathname !== "/" &&
    !currentPathname.startsWith("/login") &&
    !currentPathname.startsWith("/invite/")
  );
}

export async function authFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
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
    if (shouldRedirectOn401(pathname, window.location.pathname)) {
      queryClient.clear();
      const next = window.location.pathname + window.location.search;
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- global fetch interceptor outside React
      window.location.assign(`/login?next=${encodeURIComponent(next)}`);
    }
  }
  return response;
}

export const api = createClient<paths>({ baseUrl: "", fetch: authFetch });

export async function unwrap<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await promise;
  if (error !== undefined && error !== null) {
    throw ApiError.fromBody(response.status, error);
  }
  if (!response.ok) {
    throw ApiError.fromBody(response.status, error);
  }
  return data as T;
}

/** `If-Match` for a record as it was loaded; none means "overwrite" (ADR 0067). */
export function ifMatch(updatedAt: string | undefined): { "If-Match"?: string } {
  return updatedAt ? { "If-Match": `"${updatedAt}"` } : {};
}

export async function fetchCsrf(): Promise<void> {
  await api.GET("/api/v1/auth/csrf/");
}
