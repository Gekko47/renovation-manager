import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";

import { proxy } from "@/proxy";

describe("Phase 13 Permissions-Policy header", () => {
  it("restricts camera to self alongside the CSP nonce header", () => {
    const response = proxy(new NextRequest("http://localhost/projects/p1/capture"));
    expect(response.headers.get("Permissions-Policy")).toBe("camera=(self)");
    expect(response.headers.get("Content-Security-Policy")).toContain("default-src 'self'");
    expect(response.headers.get("Content-Security-Policy")).toContain("object-src 'none'");
  });
});
