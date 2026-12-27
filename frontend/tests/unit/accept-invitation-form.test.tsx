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

const { push, postMock } = vi.hoisted(() => ({
  push: vi.fn(),
  postMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/invite/token-1",
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { POST: postMock, GET: vi.fn() },
  };
});

import { AcceptInvitationForm } from "@/features/projects";

afterEach(() => cleanup());

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

const preview = {
  project_name: "Kitchen renovation",
  role: "builder",
  require_mfa: false,
  masked_email: "b***@example.com",
  expires_at: "2026-12-31T00:00:00Z",
};

function okResponse(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 201 } };
}

describe("AcceptInvitationForm", () => {
  beforeEach(() => {
    push.mockClear();
    postMock.mockReset();
  });

  it("shows validation errors and does not call the API when fields are empty", async () => {
    render(
      <AcceptInvitationForm
        token="token-1"
        preview={preview}
        signedInEmail={null}
      />,
      { wrapper },
    );
    fireEvent.click(
      screen.getByRole("button", {
        name: "Accept invitation and create account",
      }),
    );
    expect(await screen.findByText("Enter your display name.")).toBeTruthy();
    expect(
      screen.getByText("Use at least 12 characters."),
    ).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
  });

  it("renders the server error envelope message on 409", async () => {
    postMock.mockResolvedValue({
      data: undefined,
      error: {
        error: {
          code: "conflict",
          message: "You are already a member of this project.",
          details: {},
          request_id: "r1",
        },
      },
      response: { ok: false, status: 409 },
    });
    render(
      <AcceptInvitationForm
        token="token-1"
        preview={preview}
        signedInEmail={null}
      />,
      { wrapper },
    );
    fireEvent.change(screen.getByLabelText("Display name"), {
      target: { value: "Sam Builder" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "long-enough-password" },
    });
    fireEvent.click(
      screen.getByRole("button", {
        name: "Accept invitation and create account",
      }),
    );
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toContain(
        "You are already a member of this project.",
      ),
    );
  });

  it("redirects to login with next=project on successful new-account accept (backend starts no session)", async () => {
    postMock.mockResolvedValue(
      okResponse({ id: "m1", project: "project-9", role: "builder" }),
    );
    render(
      <AcceptInvitationForm
        token="token-1"
        preview={preview}
        signedInEmail={null}
      />,
      { wrapper },
    );
    fireEvent.change(screen.getByLabelText("Display name"), {
      target: { value: "Sam Builder" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "long-enough-password" },
    });
    fireEvent.click(
      screen.getByRole("button", {
        name: "Accept invitation and create account",
      }),
    );
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith(
        "/login?next=%2Fprojects%2Fproject-9%2Frequirements",
      ),
    );
  });

  it("signed-in mode shows accept-only button without password fields", async () => {
    postMock.mockResolvedValue(
      okResponse({ id: "m1", project: "project-9", role: "builder" }),
    );
    render(
      <AcceptInvitationForm
        token="token-1"
        preview={preview}
        signedInEmail="builder@example.com"
      />,
      {
        wrapper,
      },
    );
    expect(screen.queryByLabelText("Password")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Accept invitation" }));
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith("/projects/project-9/requirements"),
    );
    const [, init] = postMock.mock.calls[0] as [string, { body: unknown }];
    expect(init.body).toEqual({ display_name: "", password: "" });
  });
});
