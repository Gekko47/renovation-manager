import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { push, postMock, fetchCsrfMock } = vi.hoisted(() => ({
  push: vi.fn(),
  postMock: vi.fn(),
  fetchCsrfMock: vi.fn(async () => undefined),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/login",
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { POST: postMock, GET: vi.fn() },
    fetchCsrf: fetchCsrfMock,
  };
});

import { LoginForm } from "@/components/login-form";
import { MfaForm } from "@/components/mfa-form";

afterEach(() => cleanup());

function okResponse(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

describe("LoginForm", () => {
  beforeEach(() => {
    push.mockClear();
    postMock.mockReset();
    fetchCsrfMock.mockClear();
  });

  it("shows generic error on bad credentials", async () => {
    postMock.mockResolvedValue({
      data: undefined,
      error: {
        error: {
          code: "unauthenticated",
          message: "Invalid email or password",
          details: {},
          request_id: "r1",
        },
      },
      response: { ok: false, status: 401 },
    });
    render(<LoginForm />);
    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "a@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "wrong-password-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toContain(
        "Invalid email or password.",
      ),
    );
  });

  it("shows and hides the password on request", () => {
    render(<LoginForm />);
    const field = screen.getByLabelText("Password") as HTMLInputElement;
    expect(field.type).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(field.type).toBe("text");
    fireEvent.click(screen.getByRole("button", { name: "Hide password" }));
    expect(field.type).toBe("password");
  });

  it("redirects to MFA step when mfa_required", async () => {
    postMock.mockResolvedValue(okResponse({ mfa_required: true }));
    render(<LoginForm />);
    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "a@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "correct-password-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith("/mfa?next=%2F"),
    );
  });
});

describe("MfaForm", () => {
  beforeEach(() => {
    push.mockClear();
    postMock.mockReset();
  });

  it("shows generic error on bad code", async () => {
    postMock.mockResolvedValue({
      data: undefined,
      error: {
        error: {
          code: "unauthenticated",
          message: "Invalid email or password",
          details: {},
          request_id: "r2",
        },
      },
      response: { ok: false, status: 401 },
    });
    render(<MfaForm />);
    fireEvent.change(screen.getByLabelText("Code"), {
      target: { value: "000000" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Verify" }));
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toContain(
        "Invalid or expired code.",
      ),
    );
  });

  it("takes a recovery code through the same endpoint", async () => {
    postMock.mockResolvedValue(okResponse({ must_change_password: false }));
    render(<MfaForm />);
    fireEvent.click(screen.getByRole("button", { name: "Use a recovery code" }));
    fireEvent.change(screen.getByLabelText("Recovery code"), {
      target: { value: "abcd-1234" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Verify" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/"));
    expect(postMock).toHaveBeenCalledWith("/api/v1/auth/mfa/verify/", {
      body: { code: "abcd-1234" },
    });
  });
});
