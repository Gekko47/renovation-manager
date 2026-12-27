import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock, deleteMock, uploadMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  deleteMock: vi.fn(),
  uploadMock: vi.fn(),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: vi.fn(), DELETE: deleteMock },
  };
});
vi.mock("@/features/media/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/media/api")>();
  return { ...actual, uploadAssetXhr: uploadMock };
});
// jsdom cannot decode images; resizing is covered by the browser journey.
vi.mock("@/features/media/photo", () => ({
  PHOTO_ACCEPT: "image/jpeg",
  preparePhoto: async (file: File) => file,
}));

import { ToastProvider } from "@/components/ui/toast";
import { CaptureQueueProvider } from "@/features/capture";
import { AddForm } from "@/features/capture/components/add-form";
import { OptionForm } from "@/features/products";
import { StoreSheet } from "@/features/suppliers";
import { ApiError } from "@/lib/api/client";

const JOBS = "/api/v1/projects/{project_id}/ocr-jobs/";
const JOB = "/api/v1/projects/{project_id}/ocr-jobs/{id}/";
const ALL = [
  "project.view",
  "catalog.write",
  "media.upload",
  "internal.view",
  "prices.view",
];

const ok = (data: unknown) => ({
  data,
  error: undefined,
  response: { ok: true, status: 200 },
});

const LABEL = [
  {
    kind: "name",
    values: { name: "Oak worktop" },
    source_text: "Oak worktop",
    confidence: 95,
  },
  {
    kind: "price",
    values: { amount: "24.95", currency: "GBP" },
    source_text: "Now £24.95 each",
    confidence: 55,
  },
  {
    kind: "size",
    values: { width: "600", height: "40", dimension_unit: "mm" },
    source_text: "600 x 40 mm",
    confidence: 90,
  },
];

let enabled: boolean;
let capabilities: string[];
let job: Record<string, unknown>;

beforeEach(() => {
  URL.createObjectURL = () => "blob:preview";
  URL.revokeObjectURL = () => undefined;
  enabled = true;
  capabilities = ALL;
  job = { id: "job-1", status: "succeeded", suggestions: LABEL, error_code: "" };
  uploadMock.mockResolvedValue({ id: "asset-1", status: "ready" });
  deleteMock.mockResolvedValue(ok(undefined));
  postMock.mockImplementation(async (route: string) =>
    ok(route === JOBS ? job : { id: "x" }),
  );
  getMock.mockImplementation(async (route: string) => {
    if (route === "/api/v1/auth/me/")
      return ok({ id: "u", features: { ocr_import: enabled } });
    if (route === "/api/v1/projects/{id}/")
      return ok({
        id: "project-1",
        currency: "EUR",
        price_basis: "inclusive",
        my_membership: { id: "m1", role: "owner", capabilities },
      });
    if (route === JOB) return ok(job);
    if (route.endsWith("/rooms/"))
      return ok({ count: 1, results: [{ id: "room-1", name: "Kitchen", room_type: "kitchen" }] });
    if (route.endsWith("/categories/"))
      return ok({ count: 1, results: [{ id: "type-1", name: "Worktop", kind: "worktop" }] });
    if (route.endsWith("/requirements/{id}/"))
      return ok({ id: "req-1", name: "Worktop", room: "room-1", category: "type-1" });
    if (route.endsWith("/assets/{id}/")) return ok({ id: "asset-1", status: "ready" });
    return ok({ count: 0, next: null, previous: null, results: [] });
  });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function show(form: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <CaptureQueueProvider userId="u">{form}</CaptureQueueProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

const valueOf = (label: string) => screen.getByLabelText<HTMLInputElement>(label).value;
const photo = () => new File(["label"], "label.jpg", { type: "image/jpeg" });
const pick = async () =>
  fireEvent.change(await screen.findByLabelText(/^Choose photos?$/), {
    target: { files: [photo()] },
  });
const read = async () =>
  fireEvent.click(await screen.findByRole("button", { name: "Read text from photo" }));

/** The Add form with a photo and a type chosen, because labels are read for an alternative. */
const showAdd = () =>
  show(<AddForm projectId="project-1" start={{ itemId: "req-1" }} onSaved={() => {}} />);

describe("reading text from a photo", () => {
  it("offers details that are only filled in by a tap, and deletes the copy it read", async () => {
    showAdd();
    await pick();
    await read();
    fireEvent.click(await screen.findByRole("button", { name: "Use this for Price" }));
    expect(valueOf("Price (optional)")).toBe("24.95");
    expect(valueOf("Currency")).toBe("GBP");
    expect(valueOf("Name (optional)")).toBe("");
    expect(screen.getByText("On the photo: Now £24.95 each")).toBeTruthy();
    expect(screen.getAllByText("Hard to read")).toHaveLength(1);
    // This form has no size fields.
    expect(screen.queryByRole("button", { name: "Use this for Size" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Use all" }));
    expect(valueOf("Name (optional)")).toBe("Oak worktop");
    expect(screen.getByText("Filled in: name, price. Not saved yet.")).toBeTruthy();
    expect(uploadMock.mock.calls[0][2]).toMatchObject({ visibility: "internal" });
    expect(deleteMock).toHaveBeenCalledTimes(1);
    expect(postMock.mock.calls.map(([route]) => route)).toEqual([JOBS]);
  });

  it("offers several names or prices and fills in only one of them", async () => {
    job.suggestions = [
      ...LABEL,
      {
        kind: "price",
        values: { amount: "29.95", currency: "GBP" },
        source_text: "£29.95",
        confidence: 95,
      },
    ];
    showAdd();
    await pick();
    await read();
    fireEvent.click(
      await screen.findByRole("button", { name: "Use this for Price: GBP 29.95" }),
    );
    expect(valueOf("Price (optional)")).toBe("29.95");
    fireEvent.click(screen.getByRole("button", { name: "Use the first of each" }));
    expect(valueOf("Price (optional)")).toBe("24.95");
    expect(valueOf("Name (optional)")).toBe("Oak worktop");
    expect(
      screen.getAllByRole("button", { name: /for Price/ }).map((b) => b.textContent),
    ).toEqual(["Used", "Use this"]);
  });

  it("explains a failure, still deletes the copy, and keeps what was typed", async () => {
    job = { id: "job-1", status: "failed", suggestions: [], error_code: "timeout" };
    showAdd();
    await pick();
    fireEvent.change(screen.getByLabelText("Name (optional)"), {
      target: { value: "Mine" },
    });
    await read();
    expect((await screen.findByRole("alert")).textContent).toContain(
      "We couldn't read this photo.",
    );
    expect(valueOf("Name (optional)")).toBe("Mine");
    expect(deleteMock).toHaveBeenCalledTimes(1);
  });

  it("waits for the photo check and for the worker", async () => {
    uploadMock.mockResolvedValue({ id: "asset-1", status: "pending_scan" });
    const done = job;
    postMock.mockResolvedValue(ok({ ...done, status: "pending", suggestions: [] }));
    showAdd();
    await pick();
    await read();
    expect(await screen.findByRole("button", { name: "Use this for Name" })).toBeTruthy();
    const asked = getMock.mock.calls.map(([route]) => String(route));
    expect(asked).toContain("/api/v1/projects/{project_id}/assets/{id}/");
    expect(asked).toContain(JOB);
  });

  it("says when too many photos were read", async () => {
    postMock.mockRejectedValue(
      new ApiError(429, {
        code: "throttled",
        message: "Slow down",
        details: {},
        request_id: "r",
      }),
    );
    showAdd();
    await pick();
    await read();
    expect((await screen.findByRole("alert")).textContent).toContain("Too many photos");
  });

  it("drops the answer for a photo that was replaced", async () => {
    showAdd();
    await pick();
    await read();
    await screen.findByRole("button", { name: "Use this for Name" });
    await pick();
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Use this for Name" })).toBeNull(),
    );
  });

  it("is not there when switched off or without the rights", async () => {
    enabled = false;
    const first = showAdd();
    await pick();
    await screen.findByRole("button", { name: /^Remove photo/ });
    expect(screen.queryByRole("button", { name: "Read text from photo" })).toBeNull();
    first.unmount();

    enabled = true;
    capabilities = ALL.filter((name) => name !== "media.upload");
    show(<OptionForm projectId="project-1" requirementId="req-1" />);
    await waitFor(() => expect(getMock).toHaveBeenCalledWith("/api/v1/auth/me/"));
    expect(screen.queryByText("Fill in from a photo")).toBeNull();
  });

  it("fills in the size of an alternative", async () => {
    show(<OptionForm projectId="project-1" requirementId="req-1" />);
    fireEvent.click(await screen.findByText("Fill in from a photo"));
    await pick();
    await read();
    fireEvent.click(await screen.findByRole("button", { name: "Use this for Size" }));
    expect(valueOf("Width")).toBe("600");
    expect(valueOf("Height")).toBe("40");
    expect(screen.queryByRole("button", { name: "Use this for Price" })).toBeNull();
  });

  it("fills in a store from a business card", async () => {
    job.suggestions = [
      {
        kind: "phone",
        values: { phone: "01 555 0100" },
        source_text: "Tel 01 555 0100",
        confidence: 90,
      },
    ];
    show(<StoreSheet projectId="project-1" open onOpenChange={() => undefined} />);
    fireEvent.click(await screen.findByText("Fill in from a photo"));
    await pick();
    await read();
    fireEvent.click(await screen.findByRole("button", { name: "Use this for Phone" }));
    expect(valueOf("Phone (optional)")).toBe("01 555 0100");
    expect(postMock.mock.calls[0][1]).toMatchObject({
      body: { asset: "asset-1", target: "store" },
    });
  });
});
