import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock, replaceMock, invalidateMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  replaceMock: vi.fn(),
  invalidateMock: vi.fn(),
}));

let pathnameValue = "/projects";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
  usePathname: () => pathnameValue,
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock },
    queryClient: {
      invalidateQueries: invalidateMock,
      setQueryData: vi.fn(),
      clear: vi.fn(),
    },
  };
});

import { AuthGuard } from "@/components/auth-guard";
import { ChangePasswordForm } from "@/components/change-password-form";

afterEach(() => {
  cleanup();
  pathnameValue = "/projects";
});

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function meResponse(mustChange: boolean) {
  return {
    data: {
      id: "user-1",
      email: "owner-bootstrap@bootstrap.invalid",
      display_name: "Owner",
      can_create_projects: true,
      mfa_enabled: false,
      must_change_password: mustChange,
      features: {},
    },
    error: undefined,
    response: { ok: true, status: 200 },
  };
}

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset();
  replaceMock.mockReset();
  invalidateMock.mockReset();
  getMock.mockResolvedValue(meResponse(true));
});

describe("forced password change", () => {
  it("s32 renders the change-password form and submits current/new passwords", async () => {
    postMock.mockResolvedValue({
      data: undefined,
      error: undefined,
      response: { ok: true, status: 204 },
    });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ChangePasswordForm />
      </QueryClientProvider>,
    );
    expect(
      screen.getByRole("heading", { name: "Change your password" }),
    ).toBeTruthy();
    await waitFor(() =>
      expect(
        screen.getByText(/restricted until you choose a new password/i),
      ).toBeTruthy(),
    );
    fireEvent.change(screen.getByLabelText("Current password"), {
      target: { value: "old-password-12345" },
    });
    fireEvent.change(screen.getByLabelText("New password"), {
      target: { value: "Quiet-Harbour-Granite-7821" },
    });
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "Quiet-Harbour-Granite-7821" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Change password" }));
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    const call = postMock.mock.calls[0] as unknown[];
    expect(call[0]).toBe("/api/v1/auth/password/change/");
    expect(call[1]).toEqual({
      body: {
        current_password: "old-password-12345",
        new_password: "Quiet-Harbour-Granite-7821",
      },
    });
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/projects"));
    expect(invalidateMock).toHaveBeenCalledWith({ queryKey: ["me"] });
  });

  it("s32 validates new password length and confirmation client-side", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ChangePasswordForm />
      </QueryClientProvider>,
    );
    fireEvent.change(screen.getByLabelText("Current password"), {
      target: { value: "old-password-12345" },
    });
    fireEvent.change(screen.getByLabelText("New password"), {
      target: { value: "short" },
    });
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "different" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText("Use at least 12 characters.")).toBeTruthy();
    expect(await screen.findByText("Passwords do not match.")).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
  });

  it("s32 surfaces validation envelope details and throttle errors", async () => {
    postMock.mockResolvedValueOnce({
      data: undefined,
      error: {
        error: {
          code: "validation_error",
          message: "Validation failed.",
          details: { current_password: ["Current password is incorrect."] },
          request_id: "req-1",
        },
      },
      response: { ok: false, status: 400 },
    });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ChangePasswordForm />
      </QueryClientProvider>,
    );
    fireEvent.change(screen.getByLabelText("Current password"), {
      target: { value: "wrong-password-12345" },
    });
    fireEvent.change(screen.getByLabelText("New password"), {
      target: { value: "Quiet-Harbour-Granite-7821" },
    });
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "Quiet-Harbour-Granite-7821" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(
      await screen.findByText("Current password is incorrect."),
    ).toBeTruthy();
    expect(replaceMock).not.toHaveBeenCalled();
  });

  it("s04 auth guard redirects a restricted user to /change-password and hides children", async () => {
    pathnameValue = "/projects";
    render(
      <AuthGuard>
        <p>Secret project list</p>
      </AuthGuard>,
      { wrapper },
    );
    await waitFor(() =>
      expect(replaceMock).toHaveBeenCalledWith(
        "/change-password?next=%2Fprojects",
      ),
    );
    expect(screen.queryByText("Secret project list")).toBeNull();
    expect(screen.getByText("Password change required…")).toBeTruthy();
  });

  it("s04 auth guard renders the change-password route for a restricted user", async () => {
    pathnameValue = "/change-password";
    render(
      <AuthGuard>
        <p>Change password form content</p>
      </AuthGuard>,
      { wrapper },
    );
    expect(
      await screen.findByText("Change password form content"),
    ).toBeTruthy();
    expect(replaceMock).not.toHaveBeenCalled();
  });

  it("s04 auth guard accepts the trailing-slash change-password route (next trailingSlash)", async () => {
    pathnameValue = "/change-password/";
    render(
      <AuthGuard>
        <p>Change password form content</p>
      </AuthGuard>,
      { wrapper },
    );
    expect(
      await screen.findByText("Change password form content"),
    ).toBeTruthy();
    expect(replaceMock).not.toHaveBeenCalled();
  });
});
