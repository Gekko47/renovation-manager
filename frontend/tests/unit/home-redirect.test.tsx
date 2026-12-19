import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { replaceMock, useMeMock } = vi.hoisted(() => ({
  replaceMock: vi.fn(),
  useMeMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
}));

vi.mock("@/components/auth-guard", () => ({
  useMe: useMeMock,
}));

import {
  HomeRedirect,
  homeRedirectTarget,
} from "@/components/home-redirect";
import { ApiError } from "@/lib/api/client";

import type { Me } from "@/components/auth-guard";

function me(overrides: Partial<Me> = {}): Me {
  return {
    id: "user-1",
    email: "owner@example.com",
    display_name: "Olivia Owner",
    can_create_projects: true,
    mfa_enabled: false,
    must_change_password: false,
    features: {},
    ...overrides,
  } as Me;
}

beforeEach(() => {
  replaceMock.mockReset();
  useMeMock.mockReset();
});

afterEach(() => cleanup());

describe("homeRedirectTarget", () => {
  it("waits while loading and maps signed-in states", () => {
    expect(
      homeRedirectTarget({ data: undefined, isLoading: true, error: null }),
    ).toBeNull();
    expect(
      homeRedirectTarget({ data: me(), isLoading: false, error: null }),
    ).toBe("/projects");
    expect(
      homeRedirectTarget({
        data: me({ must_change_password: true }),
        isLoading: false,
        error: null,
      }),
    ).toBe("/change-password?next=%2Fprojects");
  });

  it("maps anonymous 401 to login and leaves other errors unresolved", () => {
    expect(
      homeRedirectTarget({
        data: undefined,
        isLoading: false,
        error: new ApiError(401, {
          code: "not_authenticated",
          message: "Authentication required.",
          details: {},
          request_id: "r1",
        }),
      }),
    ).toBe("/login");
    expect(
      homeRedirectTarget({
        data: undefined,
        isLoading: false,
        error: new ApiError(500, {
          code: "server_error",
          message: "Failed.",
          details: {},
          request_id: "r2",
        }),
      }),
    ).toBeNull();
    expect(
      homeRedirectTarget({
        data: undefined,
        isLoading: false,
        error: new Error("offline"),
      }),
    ).toBeNull();
  });
});

describe("HomeRedirect", () => {
  it("shows an accessible loading state before redirecting signed in", async () => {
    useMeMock.mockReturnValue({
      data: me(),
      isLoading: false,
      error: null,
    });
    render(<HomeRedirect />);
    expect(screen.getByRole("status").textContent).toContain(
      "Redirecting…",
    );
    expect(document.getElementById("main-content")?.tagName).toBe("MAIN");
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/projects"));
  });

  it("redirects forced-password sessions to change-password with next", async () => {
    useMeMock.mockReturnValue({
      data: me({ must_change_password: true }),
      isLoading: false,
      error: null,
    });
    render(<HomeRedirect />);
    await waitFor(() =>
      expect(replaceMock).toHaveBeenCalledWith(
        "/change-password?next=%2Fprojects",
      ),
    );
  });

  it("redirects signed-out visitors to login", async () => {
    useMeMock.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new ApiError(401, {
        code: "not_authenticated",
        message: "Authentication required.",
        details: {},
        request_id: "r1",
      }),
    });
    render(<HomeRedirect />);
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/login"));
  });

  it("stays on an accessible error state for non-401 failures", async () => {
    useMeMock.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new ApiError(503, {
        code: "server_error",
        message: "Unavailable.",
        details: {},
        request_id: "r2",
      }),
    });
    render(<HomeRedirect />);
    expect(screen.getByRole("alert").textContent).toContain(
      "Could not check your session.",
    );
    expect(replaceMock).not.toHaveBeenCalled();
  });
});
