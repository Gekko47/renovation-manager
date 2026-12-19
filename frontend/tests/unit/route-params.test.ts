import { describe, expect, it } from "vitest";

import { ROUTES, matchRoute } from "@/lib/route-params";

describe("route table and pathname params (Phase 6A)", () => {
  it("matches static routes with and without trailing slash", () => {
    expect(matchRoute("/")).toEqual({ pattern: "/", params: {} });
    expect(matchRoute("/login/")).toEqual({ pattern: "/login/", params: {} });
    expect(matchRoute("/login")).toEqual({ pattern: "/login/", params: {} });
    expect(matchRoute("/reset-password/confirm/")).toEqual({
      pattern: "/reset-password/confirm/",
      params: {},
    });
    expect(matchRoute("/unknown/")).toBeNull();
  });

  it("extracts dynamic project and nested route params", () => {
    expect(matchRoute("/projects/proj-123/audit/")).toEqual({
      pattern: "/projects/{id}/audit/",
      params: { id: "proj-123" },
    });
    expect(matchRoute("/projects/proj-123/")).toEqual({
      pattern: "/projects/{id}/",
      params: { id: "proj-123" },
    });
    expect(matchRoute("/projects/proj-123/capture/")).toEqual({
      pattern: "/projects/{id}/capture/",
      params: { id: "proj-123" },
    });
    expect(matchRoute("/projects/proj-123/requirements/req-9/compare/")).toEqual({
      pattern: "/projects/{id}/requirements/{reqId}/compare/",
      params: { id: "proj-123", reqId: "req-9" },
    });
    expect(matchRoute("/projects/proj-123/requirements/req-9/")).toEqual({
      pattern: "/projects/{id}/requirements/{reqId}/",
      params: { id: "proj-123", reqId: "req-9" },
    });
    expect(matchRoute("/projects/proj-123/options/opt-1/")).toEqual({
      pattern: "/projects/{id}/options/{optId}/",
      params: { id: "proj-123", optId: "opt-1" },
    });
    expect(matchRoute("/invite/tok-1/")).toEqual({
      pattern: "/invite/{token}/",
      params: { token: "tok-1" },
    });
  });

  it("matches every one of the 30 route-table shapes with and without trailing slash", () => {
    const samples: Record<string, string> = {
      "{id}": "p1",
      "{token}": "tok-1",
      "{optId}": "opt-1",
      "{oid}": "o-1",
      "{revId}": "rev-1",
      "{roomId}": "room-1",
      "{reqId}": "req-1",
      "{sid}": "s-1",
      "{vid}": "v-1",
    };
    for (const route of ROUTES) {
      const sample = route.pattern.replace(
        /\{([A-Za-z_][A-Za-z0-9_]*)\}/g,
        (_match, name: string) => samples[`{${name}}`] ?? "x",
      );
      for (const variant of [sample, sample.replace(/\/$/, "")]) {
        const match = matchRoute(variant);
        expect(match?.pattern, `${route.pattern} <- ${variant}`).toBe(
          route.pattern,
        );
        expect(Object.keys(match?.params ?? {}).sort()).toEqual(
          [...route.pattern.matchAll(/\{([A-Za-z_][A-Za-z0-9_]*)\}/g)]
            .map((item) => item[1])
            .sort(),
        );
      }
    }
    expect(ROUTES).toHaveLength(30);
  });

  it("decodes percent-encoded params and rejects path traversal", () => {
    expect(matchRoute("/invite/tok%2D1/")).toEqual({
      pattern: "/invite/{token}/",
      params: { token: "tok-1" },
    });
    expect(matchRoute("/projects/a/b/audit/")).toBeNull();
    expect(matchRoute("/projects/../audit/")).toBeNull();
  });

  it("covers every static child page route required by the plan", () => {
    const patterns = ROUTES.map((route) => route.pattern);
    for (const required of [
      "/",
      "/login/",
      "/mfa/",
      "/account/",
      "/change-password/",
      "/reset-password/",
      "/reset-password/confirm/",
      "/projects/",
      "/projects/{id}/",
      "/projects/{id}/audit/",
      "/projects/{id}/budget/",
      "/projects/{id}/capture/",
      "/projects/{id}/files/",
      "/projects/{id}/members/",
      "/projects/{id}/options/{optId}/",
      "/projects/{id}/orders/",
      "/projects/{id}/orders/{oid}/",
      "/projects/{id}/requirements/",
      "/projects/{id}/requirements/{reqId}/",
      "/projects/{id}/requirements/{reqId}/compare/",
      "/projects/{id}/rooms/",
      "/projects/{id}/rooms/{roomId}/",
      "/projects/{id}/schedules/",
      "/projects/{id}/schedules/{revId}/",
      "/projects/{id}/settings/",
      "/projects/{id}/suppliers/",
      "/projects/{id}/suppliers/{sid}/",
      "/projects/{id}/visits/",
      "/projects/{id}/visits/{vid}/",
      "/invite/{token}/",
    ]) {
      expect(patterns).toContain(required);
    }
    expect(patterns).toHaveLength(30);
  });
});
