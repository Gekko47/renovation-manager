import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  render as baseRender,
  screen,
  waitFor,
} from "@testing-library/react";
import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { replaceMock, useMeMock, getMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  replaceMock: vi.fn(),
  useMeMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
}));

vi.mock("@/components/auth-guard", () => ({
  useMe: useMeMock,
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, api: { GET: getMock } };
});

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

function render(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return baseRender(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

function projectList(...statuses: string[]) {
  return {
    count: statuses.length,
    results: statuses.map((status, index) => ({
      id: `project-${index + 1}`,
      name: `Project ${index + 1}`,
      status,
    })),
  };
}

const ok = (data: unknown) => ({
  data,
  error: undefined,
  response: { ok: true, status: 200 },
});

beforeEach(() => {
  window.localStorage.clear();
  getMock.mockReset();
  getMock.mockResolvedValue(ok(projectList()));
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
    ).toBeNull();
    expect(
      homeRedirectTarget({
        data: me(),
        isLoading: false,
        projects: projectList("active", "active"),
      }),
    ).toEqual({ kind: "route", href: "/projects" });
    expect(
      homeRedirectTarget({
        data: me({ must_change_password: true }),
        isLoading: false,
        error: null,
      }),
    ).toEqual({ kind: "route", href: "/change-password" });
  });

  it("opens the only active project unless the preference is off", () => {
    const input = {
      data: me(),
      isLoading: false,
      projects: projectList("active", "archived"),
    };
    expect(homeRedirectTarget(input)).toEqual({
      kind: "project",
      projectId: "project-1",
    });
    const list = { kind: "route", href: "/projects" };
    expect(homeRedirectTarget({ ...input, openOnlyProject: false })).toEqual(list);
    expect(
      homeRedirectTarget({ ...input, projects: undefined, projectsFailed: true }),
    ).toEqual(list);
    // More pages exist, so this may not be the only one.
    expect(
      homeRedirectTarget({
        ...input,
        projects: { ...projectList("active"), count: 51 },
      }),
    ).toEqual(list);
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
    ).toEqual({ kind: "route", href: "/login" });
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

  it("replaces `/` with the only project, so Back does not return here", async () => {
    useMeMock.mockReturnValue({ data: me(), isLoading: false, error: null });
    getMock.mockImplementation(async (path: string) =>
      path === "/api/v1/projects/"
        ? ok(projectList("active"))
        : ok({
            id: "project-1",
            my_membership: { role: "owner", capabilities: ["internal.view"] },
          }),
    );
    render(<HomeRedirect />);
    await waitFor(() =>
      expect(replaceMock).toHaveBeenCalledWith("/projects/project-1/rooms"),
    );
    expect(replaceMock).toHaveBeenCalledTimes(1);
  });

  it("redirects forced-password sessions to change-password", async () => {
    useMeMock.mockReturnValue({
      data: me({ must_change_password: true }),
      isLoading: false,
      error: null,
    });
    render(<HomeRedirect />);
    await waitFor(() =>
      expect(replaceMock).toHaveBeenCalledWith(
        "/change-password",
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
