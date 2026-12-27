import { QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { useState, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock, patchMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  patchMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/projects/p/rooms/",
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: patchMock },
  };
});

import { FormFooter, useSubmit } from "@/components/form-submit";
import { ToastProvider } from "@/components/ui/toast";
import { TwoFactorGate } from "@/features/account";
import { LowStorageNotice } from "@/features/navigation/components/low-storage-notice";
import {
  ProjectExportCard,
  ProjectProvider,
  type ProjectDetail,
} from "@/features/projects";
import { updateRequirement } from "@/features/requirements/api";
import { ApiError, queryClient } from "@/lib/api/client";
import { formatBytes } from "@/lib/bytes";

const ok = (data: unknown) => ({
  data,
  error: undefined,
  response: { ok: true, status: 200 },
});
const failed = (status: number, code: string) => ({
  data: undefined,
  error: { error: { code, message: code, fields: {}, request_id: "r" } },
  response: { ok: false, status },
});

function show(ui: ReactNode) {
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>{ui}</ToastProvider>
    </QueryClientProvider>,
  );
}

const click = (name: string) =>
  fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  queryClient.clear();
  queryClient.setDefaultOptions({ queries: { retry: false } });
  vi.resetAllMocks();
});
afterEach(cleanup);

describe("someone else saved first", () => {
  function Form({
    save,
    loadLatest,
  }: {
    save: (overwrite: boolean, text: string) => Promise<void>;
    loadLatest?: () => Promise<void>;
  }) {
    const { error, submit, conflict } = useSubmit(
      "Could not save.",
      loadLatest,
    );
    const [text, setText] = useState("mine");
    return (
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit((overwrite) => save(overwrite, text));
        }}
      >
        <input
          aria-label="Name"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <FormFooter
          error={error}
          conflict={conflict}
          label="Save"
          pending={false}
        />
      </form>
    );
  }
  const conflictError = () =>
    new ApiError(412, {
      code: "edit_conflict",
      message: "Someone else changed this.",
      details: {},
      request_id: "r",
    });

  it("keeps my version only when I choose to", async () => {
    const save = vi
      .fn()
      .mockRejectedValueOnce(conflictError())
      .mockResolvedValueOnce(undefined);
    show(<Form save={save} loadLatest={vi.fn()} />);
    click("Save");
    expect(await screen.findByText("Someone else changed this.")).toBeTruthy();
    expect(save).toHaveBeenLastCalledWith(false, "mine");
    // Changes made after the conflict was shown count too.
    fireEvent.change(screen.getByLabelText("Name"), {
      target: { value: "mine, better" },
    });
    click("Save mine anyway");
    await screen.findByRole("button", { name: "Save" });
    expect(save).toHaveBeenLastCalledWith(true, "mine, better");
  });

  it("loads their version and goes back to a normal save", async () => {
    const save = vi.fn().mockRejectedValueOnce(conflictError());
    const loadLatest = vi.fn().mockResolvedValue(undefined);
    show(<Form save={save} loadLatest={loadLatest} />);
    click("Save");
    await screen.findByRole("alert");
    click("Show their version");
    await screen.findByRole("button", { name: "Save" });
    expect(loadLatest).toHaveBeenCalledOnce();
    expect(save).toHaveBeenCalledOnce();
  });

  it("says so when their version cannot be loaded", async () => {
    const save = vi.fn().mockRejectedValue(conflictError());
    const loadLatest = vi.fn().mockRejectedValue(new Error("offline"));
    show(<Form save={save} loadLatest={loadLatest} />);
    click("Save");
    await screen.findByRole("alert");
    click("Show their version");
    await screen.findByRole("button", { name: "Save" });
    expect(screen.getByRole("alert").textContent).toBe("Could not save.");
  });

  it("sends the version that was edited, and none to overwrite", async () => {
    patchMock.mockResolvedValue(ok({}));
    await updateRequirement(
      "p",
      "i",
      { name: "Tiles" },
      "2026-12-27T10:00:00Z",
    );
    expect(patchMock.mock.calls[0]?.[1].params.header).toEqual({
      "If-Match": '"2026-12-27T10:00:00Z"',
    });
    await updateRequirement("p", "i", { name: "Tiles" });
    expect(patchMock.mock.calls[1]?.[1].params.header).toEqual({});
  });
});

describe("two-factor authentication that is required", () => {
  it("takes the place of the app until the recovery codes were seen", async () => {
    getMock.mockResolvedValue(
      ok({ id: "u", mfa_enabled: false, mfa_setup_required: true }),
    );
    postMock.mockImplementation(async (path: string) => {
      if (path.endsWith("/setup/")) {
        return ok({ secret: "SECRET", provisioning_uri: "otpauth://totp/x" });
      }
      getMock.mockResolvedValue(
        ok({ id: "u", mfa_enabled: true, mfa_setup_required: false }),
      );
      return ok({ recovery_codes: ["code-one"] });
    });
    await queryClient.fetchQuery({
      queryKey: ["me"],
      queryFn: async () => (await getMock()).data,
    });
    show(
      <TwoFactorGate>
        <p>The app</p>
      </TwoFactorGate>,
    );
    expect(screen.queryByText("The app")).toBeNull();
    click("Set up authenticator app");
    fireEvent.change(await screen.findByLabelText("Code from your app"), {
      target: { value: "123456" },
    });
    click("Confirm and enable");
    expect(await screen.findByText("code-one")).toBeTruthy();
    await waitFor(() => expect(screen.getByText("On")).toBeTruthy());
    expect(screen.queryByText("The app")).toBeNull();
    click("Done");
    expect(await screen.findByText("The app")).toBeTruthy();
  });

  it("explains why one project stays closed", async () => {
    getMock.mockResolvedValue(failed(403, "mfa_setup_required"));
    show(
      <ProjectProvider>
        <p>The project</p>
      </ProjectProvider>,
    );
    const link = await screen.findByRole("link", {
      name: "Set it up in your account",
    });
    expect(link.getAttribute("href")).toBe("/account");
    expect(screen.queryByText("The project")).toBeNull();
  });
});

describe("storage warning", () => {
  it("shows what is left, and nothing when there is enough", async () => {
    getMock.mockResolvedValue(
      ok({ id: "u", low_storage: { free_bytes: 3.4 * 1024 ** 3 } }),
    );
    const { unmount } = show(<LowStorageNotice />);
    expect((await screen.findByRole("status")).textContent).toContain(
      "3.4 GB left",
    );
    unmount();
    queryClient.setQueryData(["me"], { id: "u", low_storage: null });
    getMock.mockResolvedValue(ok({ id: "u", low_storage: null }));
    show(<LowStorageNotice />);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("writes sizes for people", () => {
    expect(
      [500, 2048, 15 * 1024 ** 2, 1.25 * 1024 ** 3].map(formatBytes),
    ).toEqual(["500 B", "2 KB", "15 MB", "1.3 GB"]);
  });
});

describe("download everything", () => {
  const project = (capabilities: string[]) =>
    ({
      id: "p",
      my_membership: { id: "m", role: "owner", capabilities },
    }) as unknown as ProjectDetail;
  const latest = (overrides: object) =>
    ok({
      count: 1,
      results: [
        {
          id: "x",
          status: "ready",
          error_code: "",
          size_bytes: 2048,
          ready_at: "2026-12-27T10:00:00Z",
          expires_at: "2027-01-03T10:00:00Z",
          ...overrides,
        },
      ],
    });

  it("is for owners only", () => {
    show(<ProjectExportCard project={project(["project.view"])} />);
    expect(screen.queryByText("Download everything")).toBeNull();
    expect(getMock).not.toHaveBeenCalled();
  });

  it("starts one, then waits for it", async () => {
    getMock.mockResolvedValueOnce(ok({ count: 0, results: [] }));
    getMock.mockResolvedValue(latest({ status: "generating" }));
    postMock.mockResolvedValue(ok({ id: "x", status: "generating" }));
    show(<ProjectExportCard project={project(["project.manage"])} />);
    const button = await screen.findByRole("button", {
      name: "Prepare download",
    });
    await waitFor(() => expect(button.hasAttribute("disabled")).toBe(false));
    fireEvent.click(button);
    expect((await screen.findByRole("status")).textContent).toContain(
      "Collecting everything",
    );
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("links to the finished file", async () => {
    getMock.mockResolvedValue(latest({}));
    show(<ProjectExportCard project={project(["project.manage"])} />);
    const link = await screen.findByRole("link", {
      name: "Download zip (2 KB)",
    });
    expect(link.getAttribute("href")).toBe(
      "/api/v1/projects/p/exports/x/download/",
    );
  });

  it.each([
    [{ status: "failed", error_code: "not_enough_space" }, /enough free space/],
    [
      { status: "failed", error_code: "generation_failed" },
      /could not be made/,
    ],
    [{ status: "expired", ready_at: null }, /removed after a week/],
  ])("explains %o", async (state, message) => {
    getMock.mockResolvedValue(latest(state));
    show(<ProjectExportCard project={project(["project.manage"])} />);
    expect(await screen.findByText(message)).toBeTruthy();
    expect(screen.queryByRole("link")).toBeNull();
    expect(
      screen.getByRole("button", { name: "Make a new download" }),
    ).toBeTruthy();
  });
});
