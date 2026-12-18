import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return actual;
});

import { DELETE, GET, METHODS, PATCH, POST } from "@/app/api/[...path]/route";
import { GET as healthzGet } from "@/app/healthz/route";
import {
  ApiError,
  authFetch,
  getCsrfTokenFromCookie,
  isPublic401Path,
  unwrap,
} from "@/lib/api/client";

const originalEnv = { ...process.env };

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  process.env = { ...originalEnv };
});

beforeEach(() => {
  process.env.BACKEND_INTERNAL_URL = "http://backend:8000";
  process.env.PUBLIC_APP_URL = "https://app.example.com";
  process.env.UPLOAD_MAX_BYTES = "1000";
});

describe("API client error and helper behaviour", () => {
  it("builds ApiError from envelopes and tolerates missing fields", () => {
    const error = ApiError.fromBody(400, {
      error: { code: "validation_error", message: "Bad input", details: { name: ["Required"] }, request_id: "r1" },
    });
    expect(error.name).toBe("ApiError");
    expect(error.status).toBe(400);
    expect(error.code).toBe("validation_error");
    expect(error.message).toBe("Bad input");
    expect(error.details).toEqual({ name: ["Required"] });
    expect(error.requestId).toBe("r1");

    const fallback = ApiError.fromBody(500, null);
    expect(fallback.code).toBe("server_error");
    expect(fallback.message).toBe("Request failed.");
    expect(fallback.details).toEqual({});
    expect(fallback.requestId).toBe("");
  });

  it("recognises public 401 paths and extracts CSRF tokens from cookies", () => {
    expect(isPublic401Path("/api/v1/auth/login/")).toBe(true);
    expect(isPublic401Path("/api/v1/auth/password/reset/request/")).toBe(true);
    expect(isPublic401Path("/api/v1/invitations/token-1/accept/")).toBe(true);
    expect(isPublic401Path("/api/v1/invitations/accept/")).toBe(false);
    expect(isPublic401Path("/api/v1/projects/")).toBe(false);

    expect(getCsrfTokenFromCookie("theme=dark; csrftoken=abc%3D123; other=1")).toBe("abc=123");
    expect(getCsrfTokenFromCookie("theme=dark")).toBeNull();
  });

  it("authFetch adds CSRF for mutations, bootstraps a missing cookie, and keeps GET simple", async () => {
    document.cookie = "csrftoken=token-123";
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    const getResponse = await authFetch("http://localhost/api/v1/projects/");
    expect(getResponse.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const getRequest = fetchMock.mock.calls[0]?.[0] as Request;
    expect(getRequest.method).toBe("GET");
    expect(getRequest.headers.get("X-CSRFToken")).toBeNull();

    fetchMock.mockClear();
    await authFetch("http://localhost/api/v1/projects/", { method: "POST", body: "{}" });
    const postRequest = fetchMock.mock.calls[0]?.[0] as Request;
    expect(postRequest.headers.get("X-CSRFToken")).toBe("token-123");
    expect(fetchMock.mock.calls[0]?.[1]).toEqual({ credentials: "include" });

    document.cookie = "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = input instanceof Request ? input.url : String(input);
      if (url.includes("/api/v1/auth/csrf/")) {
        document.cookie = "csrftoken=boot-456";
        return new Response(null, { status: 204 });
      }
      return new Response(null, { status: 201 });
    });
    await authFetch("http://localhost/api/v1/projects/", { method: "PATCH", body: "{}" });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const bootstrapCall = fetchMock.mock.calls[0]?.[0] as string;
    expect(bootstrapCall).toBe("/api/v1/auth/csrf/");
    const patchedRequest = fetchMock.mock.calls[1]?.[0] as Request;
    expect(patchedRequest.headers.get("X-CSRFToken")).toBe("boot-456");

    // Bootstrap failure still sends the request (without a CSRF header).
    document.cookie = "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
    fetchMock.mockReset();
    fetchMock.mockRejectedValueOnce(new Error("csrf offline"));
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 201 }));
    await authFetch("http://localhost/api/v1/projects/", { method: "POST", body: "{}" });
    const retriedRequest = fetchMock.mock.calls[1]?.[0] as Request;
    expect(retriedRequest.headers.get("X-CSRFToken")).toBeNull();
  });

  it("authFetch does not redirect for public 401 paths or when already on /login", async () => {
    window.history.replaceState({}, "", "/login");
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 401 }));
    vi.stubGlobal("fetch", fetchMock);
    const response = await authFetch("http://localhost/api/v1/auth/login/", { method: "POST", body: "{}" });
    expect(response.status).toBe(401);
    window.history.replaceState({}, "", "/");
  });

  it("unwrap returns data and throws ApiError for error/non-ok responses", async () => {
    const success = await unwrap(Promise.resolve({ data: { id: 1 }, error: undefined, response: { ok: true, status: 200 } as Response }));
    expect(success).toEqual({ id: 1 });

    await expect(
      unwrap(
        Promise.resolve({
          data: undefined,
          error: { error: { code: "bad_request", message: "Bad", details: {}, request_id: "r" } },
          response: { ok: false, status: 400 } as Response,
        }),
      ),
    ).rejects.toMatchObject({ status: 400, code: "bad_request", message: "Bad" });

    await expect(
      unwrap(Promise.resolve({ data: undefined, error: null, response: { ok: false, status: 503 } as Response })),
    ).rejects.toMatchObject({ status: 503, code: "server_error" });
  });

});

describe("API proxy route handler", () => {
  it("forwards allowed paths with filtered headers and response headers", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response("upstream-body", {
        status: 201,
        headers: {
          "content-type": "application/json",
          "x-secret": "must-not-leak",
          "set-cookie": "sessionid=abc; Path=/; HttpOnly",
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const request = new NextRequest("http://localhost/api/v1/projects/?a=1", {
      headers: {
        accept: "application/json",
        authorization: "Bearer secret",
        "x-request-id": "req-1",
        cookie: "sessionid=abc",
      },
    });
    const response = await GET(request);
    expect(response.status).toBe(201);
    expect(await response.text()).toBe("upstream-body");
    expect(response.headers.get("content-type")).toBe("application/json");
    expect(response.headers.get("x-secret")).toBeNull();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://backend:8000/api/v1/projects/?a=1");
    expect(init.method).toBe("GET");
    expect(init.redirect).toBe("manual");
    const headers = init.headers as Headers;
    expect(headers.get("accept")).toBe("application/json");
    expect(headers.get("authorization")).toBeNull();
    expect(headers.get("x-request-id")).toBe("req-1");
    expect(headers.get("x-forwarded-host")).toBe("app.example.com");
    expect(headers.get("x-forwarded-proto")).toBe("https");
    expect(headers.get("x-forwarded-for")).toBeNull();
  });

  it("rejects non-/api/v1 paths and traversal with 404 without calling upstream", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const disallowed = await GET(new NextRequest("http://localhost/api/other"));
    expect(disallowed.status).toBe(404);
    expect(await disallowed.json()).toEqual({ error: { code: "not_found", message: "Not found." } });

    const traversal = await GET(new NextRequest("http://localhost/api/v1/%2e%2e/secret"));
    expect(traversal.status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects oversize requests with 413 and supports mutating methods", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    const oversize = await GET(
      new NextRequest("http://localhost/api/v1/projects/", { headers: { "content-length": "2000000" } }),
    );
    expect(oversize.status).toBe(413);
    expect(await oversize.json()).toEqual({
      error: { code: "payload_too_large", message: "Payload too large." },
    });
    expect(fetchMock).not.toHaveBeenCalled();

    for (const [method, handler] of [
      ["POST", POST],
      ["PATCH", PATCH],
      ["DELETE", DELETE],
    ] as const) {
      fetchMock.mockClear();
      const request = new NextRequest("http://localhost/api/v1/projects/", {
        method,
        body: method === "DELETE" ? undefined : "{}",
        headers: {
          "content-type": "application/json",
          "x-forwarded-for": "203.0.113.9",
          "x-forwarded-proto": "http",
          "x-forwarded-host": "evil.example",
        },
      });
      const response = await handler(request);
      expect(response.status).toBe(204);
      const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
      expect(init.method).toBe(method);
      const headers = init.headers as Headers;
      // ADR 0043 NO-GO fallback: inbound forwarded headers are never trusted
      // or relayed by the Node hop; proto/host come from PUBLIC_APP_URL only.
      expect(headers.get("x-forwarded-for")).toBeNull();
      expect(headers.get("x-forwarded-proto")).toBe("https");
      expect(headers.get("x-forwarded-host")).toBe("app.example.com");
      if (method === "DELETE") {
        expect(init.body).toBeUndefined();
      } else {
        expect(init.body).toBeTruthy();
      }
    }
    expect(METHODS).toEqual(["GET", "POST", "PATCH", "DELETE"]);
  });

  it("fails closed when BACKEND_INTERNAL_URL has a non-HTTP protocol", async () => {
    process.env.BACKEND_INTERNAL_URL = "ftp://backend:8000";
    await expect(GET(new NextRequest("http://localhost/api/v1/projects/"))).rejects.toThrow(
      "Invalid BACKEND_INTERNAL_URL",
    );
  });

  it("healthz returns ok JSON", async () => {
    const response = healthzGet();
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ status: "ok" });
  });
});
