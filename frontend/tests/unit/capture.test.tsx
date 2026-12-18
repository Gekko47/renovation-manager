import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState, type ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock, patchMock, uploadMock, ponyfillFormats, ponyfillDetectMock } =
  vi.hoisted(() => ({
    getMock: vi.fn(),
    postMock: vi.fn(),
    patchMock: vi.fn(),
    uploadMock: vi.fn(),
    ponyfillFormats: [] as string[][],
    ponyfillDetectMock: vi.fn(),
  }));

vi.mock("barcode-detector/ponyfill", () => {
  class PonyfillBarcodeDetector {
    constructor(options?: { formats?: string[] }) {
      ponyfillFormats.push(options?.formats ?? []);
    }
    detect = ponyfillDetectMock;
  }
  return { BarcodeDetector: PonyfillBarcodeDetector };
});

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: patchMock, DELETE: vi.fn() },
  };
});

vi.mock("@/features/media", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/media")>();
  return { ...actual, uploadAssetXhr: uploadMock };
});

import { ApiError } from "@/lib/api/client";
import { BarcodeField, CaptureFlow } from "@/features/products";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  ponyfillFormats.length = 0;
  ponyfillDetectMock.mockReset();
  delete (globalThis as unknown as { BarcodeDetector?: unknown }).BarcodeDetector;
});

beforeAll(() => {
  HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
});

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

interface DraftRow {
  id: string;
  project: string;
  requirement: string | null;
  is_draft: boolean;
  name: string;
  description: string;
  barcode: string;
  status: string;
  [key: string]: unknown;
}

let drafts: DraftRow[];

function makeDraft(overrides: Partial<DraftRow> = {}): DraftRow {
  return {
    id: "draft-1",
    project: "project-1",
    requirement: null,
    is_draft: true,
    name: "Oak tap",
    description: "",
    barcode: "",
    status: "candidate",
    ...overrides,
  };
}

function setupApi(
  capabilities: string[],
  opts: {
    role?: string;
    createError?: unknown;
    completeErrorOnce?: unknown;
    suppliersDelay?: Promise<void>;
  } = {},
) {
  drafts = [];
  let completeAttempts = 0;
  const role = opts.role ?? "owner";
  getMock.mockImplementation((path: string) => {
    const route = String(path ?? "");
    if (route === "/api/v1/projects/{id}/") {
      return Promise.resolve(
        ok({
          id: "project-1",
          name: "House",
          status: "active",
          currency: "EUR",
          price_basis: "inclusive",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
          my_membership: { id: "m1", role, capabilities },
        }),
      );
    }
    if (route === "/api/v1/projects/{project_id}/options/") {
      return Promise.resolve(
        ok({ count: drafts.length, next: null, previous: null, results: [...drafts] }),
      );
    }
    if (route === "/api/v1/projects/{project_id}/rooms/") {
      return Promise.resolve(
        ok({
          count: 2,
          next: null,
          previous: null,
          results: [
            { id: "room-1", name: "Kitchen" },
            { id: "room-2", name: "Bathroom" },
          ],
        }),
      );
    }
    if (route === "/api/v1/projects/{project_id}/requirements/") {
      return Promise.resolve(
        ok({
          count: 2,
          next: null,
          previous: null,
          results: [
            { id: "req-1", name: "Worktop", room: "room-1" },
            { id: "req-2", name: "Basin", room: "room-2" },
          ],
        }),
      );
    }
    if (route === "/api/v1/projects/{project_id}/suppliers/") {
      return Promise.resolve(opts.suppliersDelay).then(() =>
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [{ id: "sup-1", name: "Acme Supplies" }],
        }),
      );
    }
    return Promise.resolve(ok({ count: 0, next: null, previous: null, results: [] }));
  });

  postMock.mockImplementation((path: string, init?: { body?: Record<string, unknown> }) => {
    const route = String(path ?? "");
    const body = init?.body ?? {};
    if (route === "/api/v1/projects/{project_id}/options/") {
      if (opts.createError) return Promise.reject(opts.createError);
      const created = makeDraft({
        id: `draft-${drafts.length + 1}`,
        name: String(body.name ?? ""),
        description: String(body.description ?? ""),
        barcode: String(body.barcode ?? ""),
      });
      drafts = [created, ...drafts];
      return Promise.resolve(ok(created));
    }
    if (route === "/api/v1/projects/{project_id}/options/{id}/complete/") {
      completeAttempts += 1;
      if (opts.completeErrorOnce && completeAttempts === 1) {
        return Promise.reject(opts.completeErrorOnce);
      }
      const id = route.includes("{id}") ? String(body.option_id ?? "") : "";
      const current = drafts.find((d) => d.id === id) ?? drafts[0];
      drafts = drafts.filter((d) => d.id !== current?.id);
      return Promise.resolve(
        ok({
          ...(current ?? makeDraft()),
          is_draft: false,
          requirement: String(body.requirement ?? ""),
          status: "candidate",
        }),
      );
    }
    if (route === "/api/v1/projects/{project_id}/options/{option_id}/offers/") {
      return Promise.resolve(ok({ id: "offer-1", supplier: body.supplier }));
    }
    if (route.includes("/prices/")) {
      return Promise.resolve(ok({ id: "price-1", ...body }));
    }
    return Promise.resolve(ok({}));
  });
  patchMock.mockImplementation((_path: string, init?: { body?: Record<string, unknown> }) => {
    const body = init?.body ?? {};
    const current = drafts[0] ?? makeDraft();
    const updated = {
      ...current,
      name: String(body.name ?? current.name),
      description: String(body.description ?? current.description),
      barcode: String(body.barcode ?? current.barcode),
    };
    drafts = drafts.map((d) => (d.id === updated.id ? updated : d));
    return Promise.resolve(ok(updated));
  });
}

async function fillLabel(value = "Oak tap") {
  const label = await screen.findByLabelText("Label");
  fireEvent.change(label, { target: { value } });
  return label;
}

describe("Phase 13 barcode scanner", () => {
  beforeEach(() => {
    setupApi(["project.view", "catalog.write", "media.upload", "internal.view"]);
    uploadMock.mockResolvedValue({ id: "asset-1" });
  });

  it("native detector is feature-detected, restricted formats, detection fills manual input and stops tracks", async () => {
    const formats: string[][] = [];
    const stop = vi.fn();
    class NativeDetector {
      constructor(options?: { formats?: string[] }) {
        formats.push(options?.formats ?? []);
      }
      detect = vi.fn().mockResolvedValue([{ rawValue: "5901234123457" }]);
    }
    (globalThis as unknown as { BarcodeDetector: unknown }).BarcodeDetector = NativeDetector;
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop }],
    });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia },
    });

    function Harness() {
      const [value, setValue] = useState("");
      return <BarcodeField value={value} onChange={setValue} />;
    }
    render(<Harness />);
    fireEvent.click(screen.getByRole("button", { name: "Scan barcode" }));
    const input = screen.getByLabelText("Barcode (optional)") as HTMLInputElement;
    await waitFor(() => expect(input.value).toBe("5901234123457"));
    expect(formats[0]).toEqual(["ean_8", "ean_13", "upc_a", "upc_e", "code_128"]);
    expect(getUserMedia).toHaveBeenCalledTimes(1);
    expect(stop).toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Scan barcode" })).toBeTruthy();
  });

  it("falls back to the ponyfill when native BarcodeDetector is absent", async () => {
    delete (globalThis as unknown as { BarcodeDetector?: unknown }).BarcodeDetector;
    ponyfillDetectMock.mockResolvedValue([{ rawValue: "5901234123457" }]);
    const stop = vi.fn();
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop }],
    });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia },
    });

    function Harness() {
      const [value, setValue] = useState("");
      return <BarcodeField value={value} onChange={setValue} />;
    }
    render(<Harness />);
    fireEvent.click(screen.getByRole("button", { name: "Scan barcode" }));
    const input = screen.getByLabelText("Barcode (optional)") as HTMLInputElement;
    await waitFor(() => expect(input.value).toBe("5901234123457"));
    expect(ponyfillFormats).toEqual([["ean_8", "ean_13", "upc_a", "upc_e", "code_128"]]);
    expect(ponyfillDetectMock).toHaveBeenCalled();
    expect(getUserMedia).toHaveBeenCalledTimes(1);
    expect(stop).toHaveBeenCalled();
  });

  it("permission denial shows a clear message and manual entry still works", async () => {
    class NativeDetector {
      detect = vi.fn().mockResolvedValue([]);
    }
    (globalThis as unknown as { BarcodeDetector: unknown }).BarcodeDetector = NativeDetector;
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: vi
          .fn()
          .mockRejectedValue(new DOMException("Permission denied", "NotAllowedError")),
      },
    });
    function Harness() {
      const [value, setValue] = useState("");
      return <BarcodeField value={value} onChange={setValue} />;
    }
    render(<Harness />);
    fireEvent.click(screen.getByRole("button", { name: "Scan barcode" }));
    expect(await screen.findByText(/Camera permission was denied/)).toBeTruthy();
    const input = screen.getByLabelText("Barcode (optional)") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "96385074" } });
    expect(input.value).toBe("96385074");
    expect(screen.queryByText(/Camera permission was denied/)).toBeTruthy();
  });

  it("rejects an invalid GTIN on submit before any API call", async () => {
    render(<CaptureFlow projectId="project-1" />, { wrapper });
    await fillLabel();
    fireEvent.change(screen.getByLabelText("Barcode (optional)"), {
      target: { value: "5901234123458" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByText(/Enter a valid barcode/)).toBeTruthy();
    const optionPosts = postMock.mock.calls.filter(
      (call) => String(call[0]) === "/api/v1/projects/{project_id}/options/",
    );
    expect(optionPosts).toHaveLength(0);
  });
});

describe("Phase 13 capture flow", () => {
  beforeEach(() => {
    setupApi(["project.view", "catalog.write", "media.upload", "internal.view"]);
    uploadMock.mockResolvedValue({ id: "asset-1" });
  });

  it("applies requirement and supplier query-param prefills once async options load", async () => {
    let releaseSuppliers: () => void = () => {};
    const suppliersDelay = new Promise<void>((resolve) => {
      releaseSuppliers = resolve;
    });
    setupApi(["project.view", "catalog.write", "media.upload", "internal.view"], {
      suppliersDelay,
    });
    render(
      <CaptureFlow
        projectId="project-1"
        initialRequirementId="req-2"
        initialSupplierId="sup-1"
      />,
      { wrapper },
    );
    await screen.findByText("Capture an alternative");
    expect(screen.queryByRole("option", { name: "Acme Supplies" })).toBeNull();
    releaseSuppliers();
    await waitFor(() => {
      expect(
        (screen.getByLabelText("Supplier (optional)") as HTMLSelectElement).value,
      ).toBe("sup-1");
    });
    expect(
      (screen.getByLabelText("Requirement (optional)") as HTMLSelectElement).value,
    ).toBe("req-2");
  });

  it("saves a draft with photo linked to the draft, then resume PATCHes and completes", async () => {
    render(<CaptureFlow projectId="project-1" />, { wrapper });
    await fillLabel("Oak tap");
    fireEvent.change(screen.getByLabelText("Notes (optional)"), {
      target: { value: "Shiny finish" },
    });
    fireEvent.change(screen.getByLabelText("Barcode (optional)"), {
      target: { value: "5901234123457" },
    });
    // Room picker filters the requirement list but is never stored.
    fireEvent.change(screen.getByLabelText("Room (filters requirements)"), {
      target: { value: "room-1" },
    });
    expect(screen.getByRole("option", { name: "Worktop" })).toBeTruthy();
    expect(screen.queryByRole("option", { name: "Basin" })).toBeNull();

    const file = new File([new Uint8Array([1, 2, 3])], "photo.png", { type: "image/png" });
    const fileInput = screen.getByLabelText("Photo (JPEG, PNG or WebP)");
    fireEvent.change(fileInput, { target: { files: [file] } });

    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByText("Draft saved.")).toBeTruthy();
    const createCall = postMock.mock.calls.find(
      (call) => String(call[0]) === "/api/v1/projects/{project_id}/options/",
    );
    expect(createCall?.[1]?.body).toMatchObject({
      name: "Oak tap",
      description: "Shiny finish",
      barcode: "5901234123457",
      is_draft: true,
    });
    expect(createCall?.[1]?.body).not.toHaveProperty("requirement");
    expect(createCall?.[1]?.body).not.toHaveProperty("room_id");
    expect(uploadMock).toHaveBeenCalledWith(
      "project-1",
      file,
      expect.objectContaining({
        kind: "photo",
        label: "Oak tap",
        link_type: "product_option",
        link_id: "draft-1",
      }),
      expect.any(Function),
    );
    const resume = await screen.findByRole("button", { name: "Resume" });
    expect(screen.getByText("Oak tap")).toBeTruthy();

    // Resume: values prefilled, assign requirement, Save and complete.
    fireEvent.click(resume);
    expect((screen.getByLabelText("Label") as HTMLInputElement).value).toBe("Oak tap");
    fireEvent.change(screen.getByLabelText("Requirement (optional)"), {
      target: { value: "req-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save and complete" }));
    expect(await screen.findByText("Saved and completed.")).toBeTruthy();
    const patchCall = patchMock.mock.calls.find((call) =>
      String(call[0]).includes("/options/{id}/"),
    );
    expect(patchCall?.[1]?.body).toMatchObject({
      name: "Oak tap",
      description: "Shiny finish",
      barcode: "5901234123457",
    });
    const completeCall = postMock.mock.calls.find((call) =>
      String(call[0]).includes("/complete/"),
    );
    expect(completeCall?.[1]?.body).toEqual({ requirement: "req-1" });
  });

  it("Save and complete requires a requirement", async () => {
    render(<CaptureFlow projectId="project-1" />, { wrapper });
    await fillLabel();
    fireEvent.click(screen.getByRole("button", { name: "Save and complete" }));
    expect(
      await screen.findByText("Choose a requirement to complete, or save as draft."),
    ).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
  });

  it("retry preserves File and values and reuses uploadAssetXhr without duplicating the draft", async () => {
    uploadMock
      .mockRejectedValueOnce(new Error("Upload failed. Check your connection and try again."))
      .mockResolvedValueOnce({ id: "asset-1" });
    render(<CaptureFlow projectId="project-1" />, { wrapper });
    await fillLabel("Retry me");
    fireEvent.change(screen.getByLabelText("Notes (optional)"), {
      target: { value: "Keep these notes" },
    });
    const file = new File([new Uint8Array([9])], "retry.png", { type: "image/png" });
    fireEvent.change(screen.getByLabelText("Photo (JPEG, PNG or WebP)"), {
      target: { files: [file] },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    const retryButton = await screen.findByRole("button", { name: "Retry" });
    expect((screen.getByLabelText("Label") as HTMLInputElement).value).toBe("Retry me");
    expect((screen.getByLabelText("Notes (optional)") as HTMLTextAreaElement).value).toBe(
      "Keep these notes",
    );
    expect(screen.getByText(/Selected: retry\.png/)).toBeTruthy();
    expect(uploadMock).toHaveBeenCalledTimes(1);

    fireEvent.click(retryButton);
    expect(await screen.findByText("Draft saved.")).toBeTruthy();
    expect(uploadMock).toHaveBeenCalledTimes(2);
    expect(uploadMock.mock.calls[1]?.[1]).toBe(file);
    const createCalls = postMock.mock.calls.filter(
      (call) => String(call[0]) === "/api/v1/projects/{project_id}/options/",
    );
    expect(createCalls).toHaveLength(1);
  });

  it("retry after a failed completion PATCHes edits made after the failure", async () => {
    setupApi(["project.view", "catalog.write", "media.upload", "internal.view"], {
      completeErrorOnce: new Error("complete failed"),
    });
    render(<CaptureFlow projectId="project-1" />, { wrapper });
    await fillLabel("Oak tap");
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByText("Draft saved.")).toBeTruthy();
    const resume = await screen.findByRole("button", { name: "Resume" });
    fireEvent.click(resume);
    expect((screen.getByLabelText("Label") as HTMLInputElement).value).toBe("Oak tap");

    fireEvent.change(screen.getByLabelText("Requirement (optional)"), {
      target: { value: "req-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save and complete" }));
    const retryButton = await screen.findByRole("button", { name: "Retry" });

    fireEvent.change(screen.getByLabelText("Label"), { target: { value: "Edited tap" } });
    fireEvent.click(retryButton);
    expect(await screen.findByText("Saved and completed.")).toBeTruthy();

    const patchCalls = patchMock.mock.calls.filter((call) =>
      String(call[0]).includes("/options/{id}/"),
    );
    expect(patchCalls).toHaveLength(2);
    expect(patchCalls[0]?.[1]?.body).toMatchObject({ name: "Oak tap" });
    expect(patchCalls[1]?.[1]?.body).toMatchObject({ name: "Edited tap" });
    const completeCalls = postMock.mock.calls.filter((call) =>
      String(call[0]).includes("/complete/"),
    );
    expect(completeCalls).toHaveLength(2);
  });

  it("records an optional supplier offer and price using project defaults", async () => {
    render(<CaptureFlow projectId="project-1" />, { wrapper });
    await fillLabel("Priced option");
    await screen.findByRole("option", { name: "Acme Supplies" });
    fireEvent.change(screen.getByLabelText("Supplier (optional)"), {
      target: { value: "sup-1" },
    });
    fireEvent.change(screen.getByLabelText("Price amount (optional)"), {
      target: { value: "120.50" },
    });
    expect((screen.getByLabelText("Currency (optional)") as HTMLInputElement).value).toBe(
      "EUR",
    );
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByText("Draft saved.")).toBeTruthy();
    const offerCall = postMock.mock.calls.find((call) =>
      String(call[0]).includes("/offers/"),
    );
    expect(offerCall?.[1]?.body).toMatchObject({
      supplier: "sup-1",
      availability: "unknown",
    });
    const priceCall = postMock.mock.calls.find((call) =>
      String(call[0]).includes("/prices/"),
    );
    expect(priceCall?.[1]?.body).toMatchObject({
      amount: "120.50",
      currency: "EUR",
      tax_basis: "inclusive",
      source: "manual",
      tax_rate: null,
    });
    expect(String(priceCall?.[1]?.body?.captured_on)).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it("shows API field errors from the envelope and directs ambiguous failures to check the draft list", async () => {
    setupApi(["project.view", "catalog.write", "media.upload", "internal.view"], {
      createError: new ApiError(400, {
        code: "validation_error",
        message: "Validation failed.",
        details: { name: ["Server says this name is taken."] },
        request_id: "req-1",
      }),
    });
    render(<CaptureFlow projectId="project-1" />, { wrapper });
    await fillLabel();
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    const matches = await screen.findAllByText("Server says this name is taken.");
    expect(matches.length).toBeGreaterThan(0);

    cleanup();
    setupApi(["project.view", "catalog.write", "media.upload", "internal.view"], {
      createError: new Error("network down"),
    });
    render(<CaptureFlow projectId="project-1" />, { wrapper });
    await fillLabel();
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    expect(
      await screen.findByText(/Could not confirm whether this was saved/),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "Files library" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
  });
});

describe("Phase 13 capability gating", () => {
  it("external members see the forbidden state and fire no capture queries", async () => {
    setupApi(["project.view"], { role: "builder" });
    render(<CaptureFlow projectId="project-1" />, { wrapper });
    expect(await screen.findByText(/403 — Access denied/)).toBeTruthy();
    const paths = getMock.mock.calls.map((call) => String(call[0] ?? ""));
    expect(paths).toEqual(["/api/v1/projects/{id}/"]);
  });
});
