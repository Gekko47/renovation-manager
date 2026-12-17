import { describe, expect, it } from "vitest";

import { getCsrfTokenFromCookie, isPublic401Path } from "@/lib/api/client";
import { validateNext } from "@/lib/auth";

describe("validateNext", () => {
  it("accepts same-origin relative paths", () => {
    expect(validateNext("/account")).toBe("/account");
    expect(validateNext("/projects/123?tab=x")).toBe("/projects/123?tab=x");
  });
  it("rejects external and protocol-relative URLs", () => {
    expect(validateNext("https://evil.example/phish")).toBe("/projects");
    expect(validateNext("//evil.example/phish")).toBe("/projects");
    expect(validateNext("/\\evil.example")).toBe("/projects");
    expect(validateNext(null)).toBe("/projects");
    expect(validateNext("")).toBe("/projects");
  });
});

describe("csrf cookie parsing", () => {
  it("reads csrftoken among other cookies", () => {
    expect(
      getCsrfTokenFromCookie("sessionid=abc; csrftoken=tok%3D123; other=x"),
    ).toBe("tok=123");
    expect(getCsrfTokenFromCookie("sessionid=abc")).toBeNull();
  });
});

describe("public 401 paths", () => {
  it("matches the Phase 1 public set exactly", () => {
    for (const p of [
      "/api/v1/auth/login/",
      "/api/v1/auth/mfa/verify/",
      "/api/v1/auth/csrf/",
      "/api/v1/auth/password/reset/request/",
      "/api/v1/auth/password/reset/confirm/",
    ]) {
      expect(isPublic401Path(p)).toBe(true);
    }
    expect(isPublic401Path("/api/v1/auth/me/")).toBe(false);
    expect(isPublic401Path("/api/v1/health/live")).toBe(false);
  });
});
