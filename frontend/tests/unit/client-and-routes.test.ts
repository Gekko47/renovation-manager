import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return actual;
});

import {
  ApiError,
  authFetch,
  getCsrfTokenFromCookie,
  isPublic401Path,
  shouldRedirectOn401,
  unwrap,
} from "@/lib/api/client";

const originalEnv = { ...process.env };

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  process.env = { ...originalEnv };
});

describe("API client error and helper behaviour", () => {
  it("builds ApiError from envelopes and tolerates missing fields", () => {
    const error = ApiError.fromBody(400, {
      error: {
        code: "validation_error",
        message: "Bad input",
        details: { name: ["Required"] },
        request_id: "r1",
      },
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

    expect(
      getCsrfTokenFromCookie("theme=dark; csrftoken=abc%3D123; other=1"),
    ).toBe("abc=123");
    expect(getCsrfTokenFromCookie("theme=dark")).toBeNull();
  });

  it("authFetch adds CSRF for mutations, bootstraps a missing cookie, and keeps GET simple", async () => {
    document.cookie = "csrftoken=token-123";
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), { status: 200 }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const getResponse = await authFetch("http://localhost/api/v1/projects/");
    expect(getResponse.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const getRequest = fetchMock.mock.calls[0]?.[0] as Request;
    expect(getRequest.method).toBe("GET");
    expect(getRequest.headers.get("X-CSRFToken")).toBeNull();

    fetchMock.mockClear();
    await authFetch("http://localhost/api/v1/projects/", {
      method: "POST",
      body: "{}",
    });
    const postRequest = fetchMock.mock.calls[0]?.[0] as Request;
    expect(postRequest.headers.get("X-CSRFToken")).toBe("token-123");
    expect(fetchMock.mock.calls[0]?.[1]).toEqual({ credentials: "include" });

    document.cookie =
      "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = input instanceof Request ? input.url : String(input);
      if (url.includes("/api/v1/auth/csrf/")) {
        document.cookie = "csrftoken=boot-456";
        return new Response(null, { status: 204 });
      }
      return new Response(null, { status: 201 });
    });
    await authFetch("http://localhost/api/v1/projects/", {
      method: "PATCH",
      body: "{}",
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const bootstrapCall = fetchMock.mock.calls[0]?.[0] as string;
    expect(bootstrapCall).toBe("/api/v1/auth/csrf/");
    const patchedRequest = fetchMock.mock.calls[1]?.[0] as Request;
    expect(patchedRequest.headers.get("X-CSRFToken")).toBe("boot-456");

    // Bootstrap failure still sends the request (without a CSRF header).
    document.cookie =
      "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
    fetchMock.mockReset();
    fetchMock.mockRejectedValueOnce(new Error("csrf offline"));
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 201 }));
    await authFetch("http://localhost/api/v1/projects/", {
      method: "POST",
      body: "{}",
    });
    const retriedRequest = fetchMock.mock.calls[1]?.[0] as Request;
    expect(retriedRequest.headers.get("X-CSRFToken")).toBeNull();
  });

  it("authFetch does not redirect for public 401 paths, on /login or on the root redirect", async () => {
    window.history.replaceState({}, "", "/login");
    const fetchMock = vi
      .fn()
      .mockResolvedValue(new Response(null, { status: 401 }));
    vi.stubGlobal("fetch", fetchMock);
    const response = await authFetch("http://localhost/api/v1/auth/login/", {
      method: "POST",
      body: "{}",
    });
    expect(response.status).toBe(401);

    // `/` is HomeRedirect's auth-aware client redirect: 401 navigates to
    // `/login` through React, not through the global ?next=%2F redirect.
    expect(shouldRedirectOn401("/api/v1/auth/me/", "/")).toBe(false);
    window.history.replaceState({}, "", "/");
    const rootResponse = await authFetch("http://localhost/api/v1/auth/me/");
    expect(rootResponse.status).toBe(401);
    expect(shouldRedirectOn401("/api/v1/projects/", "/projects")).toBe(true);
    expect(shouldRedirectOn401("/api/v1/projects/", "/login")).toBe(false);
    expect(shouldRedirectOn401("/api/v1/projects/", "/invite/token-1")).toBe(
      false,
    );
    expect(shouldRedirectOn401("/api/v1/auth/login/", "/projects")).toBe(false);
  });

  it("unwrap returns data and throws ApiError for error/non-ok responses", async () => {
    const success = await unwrap(
      Promise.resolve({
        data: { id: 1 },
        error: undefined,
        response: { ok: true, status: 200 } as Response,
      }),
    );
    expect(success).toEqual({ id: 1 });

    await expect(
      unwrap(
        Promise.resolve({
          data: undefined,
          error: {
            error: {
              code: "bad_request",
              message: "Bad",
              details: {},
              request_id: "r",
            },
          },
          response: { ok: false, status: 400 } as Response,
        }),
      ),
    ).rejects.toMatchObject({
      status: 400,
      code: "bad_request",
      message: "Bad",
    });

    await expect(
      unwrap(
        Promise.resolve({
          data: undefined,
          error: null,
          response: { ok: false, status: 503 } as Response,
        }),
      ),
    ).rejects.toMatchObject({ status: 503, code: "server_error" });
  });
});
