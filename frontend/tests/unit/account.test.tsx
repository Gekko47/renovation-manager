import { QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const { pushMock, replaceMock, getMock, postMock, params } = vi.hoisted(() => ({
  pushMock: vi.fn(),
  replaceMock: vi.fn(),
  getMock: vi.fn(),
  postMock: vi.fn(),
  params: { value: "" },
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
  usePathname: () => "/reset-password/confirm/",
  useSearchParams: () => new URLSearchParams(params.value),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, api: { GET: getMock, POST: postMock } };
});

import ResetPasswordConfirmPage from "@/app/(auth)/reset-password/confirm/page";
import { ToastProvider } from "@/components/ui/toast";
import { AccountSettings } from "@/features/account";
import { readPreferences } from "@/features/navigation/storage";
import { queryClient } from "@/lib/api/client";

const ok = (data: unknown) => ({
  data,
  error: undefined,
  response: { ok: true, status: 200 },
});

function renderAccount(mfa = false) {
  getMock.mockResolvedValue(
    ok({
      id: "user-1",
      email: "owner@example.com",
      display_name: "Olivia Owner",
      mfa_enabled: mfa,
    }),
  );
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <AccountSettings />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

// Radix tabs react to mouse down, not click.
async function openTab(name: string) {
  fireEvent.mouseDown(await screen.findByRole("tab", { name }));
}

function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false;
  };
});
beforeEach(() => {
  window.localStorage.clear();
  queryClient.clear();
  params.value = "";
  for (const mock of [pushMock, replaceMock, getMock, postMock]) mock.mockReset();
});
afterEach(() => cleanup());

describe("AccountSettings", () => {
  it("asks before signing out every device", async () => {
    postMock.mockResolvedValue(ok(undefined));
    renderAccount();
    await openTab("Sessions");
    fireEvent.click(screen.getByRole("button", { name: "Sign out everywhere" }));
    expect(postMock).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Sign out all devices" }));
    await waitFor(() => expect(pushMock).toHaveBeenCalledWith("/login"));
    expect(postMock.mock.calls[0][0]).toBe("/api/v1/auth/sessions/revoke-all/");
  });

  it("remembers the only-project preference on this device", async () => {
    renderAccount();
    await openTab("Preferences");
    const box = screen.getByRole("checkbox") as HTMLInputElement;
    expect(box.checked).toBe(true);
    fireEvent.click(box);
    expect(readPreferences("user-1").openOnlyProject).toBe(false);
  });

  it("shows recovery codes once after setting up two-factor", async () => {
    postMock.mockImplementation(async (path: string) =>
      path.endsWith("/setup/")
        ? ok({ secret: "SECRET", provisioning_uri: "otpauth://totp/x" })
        : ok({ recovery_codes: ["code-1", "code-2"] }),
    );
    renderAccount();
    fireEvent.click(
      await screen.findByRole("button", { name: "Set up authenticator app" }),
    );
    expect(await screen.findByTestId("mfa-secret")).toBeTruthy();
    type("Code from your app", "123456");
    fireEvent.click(screen.getByRole("button", { name: "Confirm and enable" }));
    expect(await screen.findByText("code-1")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.queryByText("code-1")).toBeNull();
  });

  it("needs the password and a code to turn two-factor off", async () => {
    postMock.mockResolvedValue(ok(undefined));
    renderAccount(true);
    fireEvent.click(await screen.findByRole("button", { name: "Turn off" }));
    const submit = () => screen.getByRole("button", { name: "Turn off" });
    fireEvent.click(submit());
    expect(await screen.findByText("Enter your password.")).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
    type("Password", "my-password-12345");
    type("Authenticator code", "123456");
    fireEvent.click(submit());
    await waitFor(() =>
      expect(postMock).toHaveBeenCalledWith("/api/v1/auth/mfa/totp/disable/", {
        body: { password: "my-password-12345", code: "123456" },
      }),
    );
    expect(
      await screen.findByText("Two-factor authentication is off."),
    ).toBeTruthy();
  });
});

describe("ResetPasswordConfirmPage", () => {
  it("still sends the token after removing it from the address bar", async () => {
    params.value = "token=reset-token";
    postMock.mockResolvedValue(ok(undefined));
    const view = render(<ResetPasswordConfirmPage />);
    expect(replaceMock).toHaveBeenCalledWith("/reset-password/confirm/");
    params.value = "";
    view.rerender(<ResetPasswordConfirmPage />);

    type("New password", "Quiet-Harbour-Granite-7821");
    type("Confirm new password", "Quiet-Harbour-Granite-7821");
    fireEvent.click(screen.getByRole("button", { name: "Set new password" }));
    expect(await screen.findByText("Password changed")).toBeTruthy();
    expect(postMock.mock.calls[0][1]).toEqual({
      body: {
        token: "reset-token",
        new_password: "Quiet-Harbour-Granite-7821",
      },
    });
  });

  it("explains a link without a token", () => {
    render(<ResetPasswordConfirmPage />);
    expect(screen.getByText(/reset link is incomplete/)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
