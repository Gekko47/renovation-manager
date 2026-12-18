/**
 * Pure proxy helpers (plan 3.2, S20). Route handler in
 * src/app/api/[...path]/route.ts is a thin wrapper around these.
 */

export const REQUEST_HEADERS = [
  "accept",
  "accept-language",
  "content-type",
  "content-length",
  "cookie",
  "x-csrftoken",
  "idempotency-key",
  "if-none-match",
] as const;

export const RESPONSE_HEADERS = [
  "content-type",
  "content-length",
  "content-disposition",
  "cache-control",
  "etag",
  "set-cookie",
  "retry-after",
  "x-request-id",
  // Phase 4 (ADR 0017 C2): authorised media content must keep its sandbox
  // CSP and nosniff headers through the frontend origin.
  "content-security-policy",
  "x-content-type-options",
] as const;

const VALID_REQUEST_ID = /^[A-Za-z0-9_-]{1,64}$/;

export function resolveRequestId(
  incoming: string | null,
  generate: () => string,
): string {
  if (incoming && VALID_REQUEST_ID.test(incoming)) return incoming;
  return generate();
}

/** Only /api/v1/ paths; reject traversal incl. encoded dots/slashes. */
export function isAllowedApiPath(pathname: string): boolean {
  if (!pathname.startsWith("/api/v1/") && pathname !== "/api/v1") return false;
  const decoded = safeDecode(pathname);
  if (decoded === null) return false;
  if (decoded.includes("..")) return false;
  if (decoded.includes("\\")) return false;
  // Encoded traversal that decodes to .. or / segments is caught above;
  // also reject raw encoded dots/slashes anywhere.
  const lower = pathname.toLowerCase();
  if (lower.includes("%2e") || lower.includes("%2f") || lower.includes("%5c"))
    return false;
  return true;
}

function safeDecode(value: string): string | null {
  try {
    return decodeURIComponent(value);
  } catch {
    return null;
  }
}

export function filterRequestHeaders(
  incoming: Headers,
  opts: {
    requestId: string;
    publicAppUrl: string;
  },
): Headers {
  const out = new Headers();
  for (const name of REQUEST_HEADERS) {
    const value = incoming.get(name);
    if (value !== null) out.set(name, value);
  }
  out.set("x-request-id", opts.requestId);
  let proto = "https";
  let host = "";
  try {
    const url = new URL(opts.publicAppUrl);
    proto = url.protocol.replace(":", "");
    host = url.host;
  } catch {
    // keep defaults; caller validates BACKEND_INTERNAL_URL/PUBLIC_APP_URL at startup
  }
  // ADR 0043 NO-GO fallback: the Next.js route handler cannot obtain the real
  // TCP peer, so it never forwards an inbound X-Forwarded-For chain. Only the
  // configured PUBLIC_APP_URL-derived proto/host are sent; Django strips all
  // forwarded headers by default (TRUSTED_PROXY_CIDRS empty = trust nothing).
  out.set("x-forwarded-proto", proto);
  if (host) out.set("x-forwarded-host", host);
  return out;
}

export function filterResponseHeaders(incoming: Headers): Headers {
  const out = new Headers();
  for (const name of RESPONSE_HEADERS) {
    const values = incoming.getSetCookie
      ? name === "set-cookie"
        ? incoming.getSetCookie()
        : []
      : [];
    if (name === "set-cookie" && values.length > 0) {
      for (const v of values) out.append("set-cookie", v);
      continue;
    }
    const value = incoming.get(name);
    if (value !== null) out.set(name, value);
  }
  return out;
}

export function isOversize(
  contentLength: string | null,
  maxBytes: number,
): boolean {
  if (!contentLength) return false;
  const n = Number(contentLength);
  return Number.isFinite(n) && n > maxBytes;
}

export function timeoutMsForPath(pathname: string): number {
  // Phase 4 (ADR 0017 H1): asset uploads live under /assets/, not /upload/.
  // Phase 11 (ADR 0024): schedule-revision issue/downloads and reports are
  // generation/download paths that need the long timeout too.
  const isUploadPath =
    /\/assets(\/|$)/.test(pathname) || pathname.includes("/assets/");
  return isUploadPath ||
    pathname.includes("upload") ||
    pathname.includes("export") ||
    pathname.includes("schedule-revisions") ||
    pathname.includes("/reports/")
    ? 120_000
    : 30_000;
}

export function buildTargetUrl(
  backendInternalUrl: string,
  pathname: string,
  search: string,
): string {
  const base = backendInternalUrl.replace(/\/$/, "");
  return `${base}${pathname}${search}`;
}
