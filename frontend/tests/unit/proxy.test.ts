import { describe, expect, it } from "vitest";

import {
  buildTargetUrl,
  filterRequestHeaders,
  filterResponseHeaders,
  isAllowedApiPath,
  isOversize,
  resolveRequestId,
  timeoutMsForPath,
} from "@/lib/proxy";

describe("test_s20_proxy_policy", () => {
  it("test_s20_forwards_only_api_v1_paths", () => {
    expect(isAllowedApiPath("/api/v1/health/ready")).toBe(true);
    expect(isAllowedApiPath("/api/v1/projects/abc/")).toBe(true);
    expect(isAllowedApiPath("/api/other")).toBe(false);
    expect(isAllowedApiPath("/healthz")).toBe(false);
    expect(isAllowedApiPath("/")).toBe(false);
  });

  it("rejects traversal incl encoded dots/slashes", () => {
    expect(isAllowedApiPath("/api/v1/../secret")).toBe(false);
    expect(isAllowedApiPath("/api/v1/%2e%2e/secret")).toBe(false);
    expect(isAllowedApiPath("/api/v1/%2fetc")).toBe(false);
    expect(isAllowedApiPath("/api/v1/..%2fsecret")).toBe(false);
    expect(isAllowedApiPath("/api/v1/%5csecret")).toBe(false);
  });

  it("strips disallowed request headers, keeps allowlist", () => {
    const incoming = new Headers({
      accept: "application/json",
      cookie: "sessionid=abc",
      host: "evil.example",
      "x-forwarded-for": "203.0.113.9",
      "x-forwarded-proto": "http",
      "x-forwarded-host": "evil.example",
      forwarded: "for=203.0.113.9;proto=http",
      "x-real-ip": "203.0.113.9",
      authorization: "Bearer x",
      "x-custom": "nope",
    });
    const out = filterRequestHeaders(incoming, {
      requestId: "req-1",
      publicAppUrl: "https://app.example.com",
    });
    expect(out.get("accept")).toBe("application/json");
    expect(out.get("cookie")).toBe("sessionid=abc");
    expect(out.get("host")).toBeNull();
    expect(out.get("authorization")).toBeNull();
    expect(out.get("x-custom")).toBeNull();
    expect(out.get("x-forwarded-host")).toBe("app.example.com");
    expect(out.get("x-forwarded-proto")).toBe("https");
    // ADR 0043 NO-GO: the Node hop cannot see the TCP peer and never relays XFF.
    expect(out.get("x-forwarded-for")).toBeNull();
    expect(out.get("forwarded")).toBeNull();
    expect(out.get("x-real-ip")).toBeNull();
    expect(out.get("x-request-id")).toBe("req-1");
  });

  it("reuses valid request id else generates", () => {
    expect(resolveRequestId("abc-123_X", () => "gen")).toBe("abc-123_X");
    expect(resolveRequestId("bad id!", () => "gen")).toBe("gen");
    expect(resolveRequestId(null, () => "gen")).toBe("gen");
    expect(resolveRequestId("x".repeat(65), () => "gen")).toBe("gen");
  });

  it("filters response headers to allowlist", () => {
    const incoming = new Headers({ "content-type": "application/json", "x-secret": "no", etag: '"1"' });
    const out = filterResponseHeaders(incoming);
    expect(out.get("content-type")).toBe("application/json");
    expect(out.get("etag")).toBe('"1"');
    expect(out.get("x-secret")).toBeNull();
  });

  it("rejects oversize bodies and picks timeouts", () => {
    expect(isOversize("999999999", 1000)).toBe(true);
    expect(isOversize("10", 1000)).toBe(false);
    expect(isOversize(null, 1000)).toBe(false);
    expect(timeoutMsForPath("/api/v1/health/ready")).toBe(30_000);
    expect(timeoutMsForPath("/api/v1/projects/x/assets/upload")).toBe(120_000);
    // Phase 4 (ADR 0017 H1): real asset upload/content paths get 120s.
    expect(timeoutMsForPath("/api/v1/projects/x/assets/")).toBe(120_000);
    expect(timeoutMsForPath("/api/v1/projects/x/assets/abc/content/")).toBe(120_000);
    expect(timeoutMsForPath("/api/v1/projects/x/requirements/")).toBe(30_000);
    // Phase 11 (ADR 0024): schedule revisions + reports get 120s.
    expect(timeoutMsForPath("/api/v1/projects/x/schedule-revisions/")).toBe(120_000);
    expect(timeoutMsForPath("/api/v1/projects/x/schedule-revisions/abc/pdf/")).toBe(120_000);
    expect(timeoutMsForPath("/api/v1/projects/x/reports/budget-summary.csv")).toBe(120_000);
  });

  it("forwards media security headers on content responses (Phase 4 C2)", () => {
    const incoming = new Headers({
      "content-type": "image/jpeg",
      "content-security-policy": "sandbox; default-src 'none'",
      "x-content-type-options": "nosniff",
      "x-secret": "no",
    });
    const out = filterResponseHeaders(incoming);
    expect(out.get("content-security-policy")).toBe("sandbox; default-src 'none'");
    expect(out.get("x-content-type-options")).toBe("nosniff");
    expect(out.get("x-secret")).toBeNull();
  });

  it("builds target from fixed backend URL only", () => {
    expect(buildTargetUrl("http://backend:8000/", "/api/v1/health/live", "?a=1")).toBe(
      "http://backend:8000/api/v1/health/live?a=1",
    );
  });
});
