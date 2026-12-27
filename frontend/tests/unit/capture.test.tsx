import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { IDBFactory } from "fake-indexeddb";
import { useState, type ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const {
  getMock,
  postMock,
  patchMock,
  uploadMock,
  pushMock,
  ponyfillFormats,
  ponyfillDetectMock,
} =
  vi.hoisted(() => ({
    getMock: vi.fn(),
    postMock: vi.fn(),
    patchMock: vi.fn(),
    uploadMock: vi.fn(),
    pushMock: vi.fn(),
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

vi.mock("@/features/media/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/media/api")>();
  return { ...actual, uploadAssetXhr: uploadMock };
});

// jsdom cannot decode images; resizing is covered by the browser journey.
vi.mock("@/features/media/photo", () => ({
  PHOTO_ACCEPT: "image/jpeg",
  preparePhoto: async (file: File) => file,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: vi.fn() }),
  usePathname: () => "/projects/project-1/capture/",
}));

import { ToastProvider } from "@/components/ui/toast";
import {
  CapturePage,
  CaptureQueueProvider,
  useCaptureQueue,
  useSignOutGuard,
} from "@/features/capture";
import type { AddStart } from "@/features/capture/add-context";
import { AddForm } from "@/features/capture/components/add-form";
import { retryDelay } from "@/features/capture/queue";
import {
  addQueued,
  listQueued,
  MAX_AGE_MS,
  MAX_BYTES,
  MAX_ITEMS,
  putQueued,
  QueueFullError,
  type QueuedCapture,
} from "@/features/capture/queue-store";
import { newCaptureId, newProgress } from "@/features/capture/send";
import { BarcodeField } from "@/features/products";
import { ApiError } from "@/lib/api/client";

const OPTIONS = "/api/v1/projects/{project_id}/options/";
const ITEMS = "/api/v1/projects/{project_id}/requirements/";
const OFFLINE = new TypeError("Failed to fetch");
const ALL = ["project.view", "catalog.write", "media.upload", "internal.view", "prices.view"];

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}
const page = (results: unknown[]) =>
  ok({ count: results.length, next: null, previous: null, results });

function rejected(status: number, details: Record<string, string[]> = {}) {
  return new ApiError(status, {
    code: "error",
    message: `Refused with ${status}.`,
    details,
    request_id: "r",
  });
}

const ROOMS = [
  { id: "room-1", name: "Kitchen", room_type: "kitchen" },
  { id: "room-2", name: "Bathroom", room_type: "bathroom" },
];
const TYPES = [
  { id: "type-floor", name: "Flooring", kind: "flooring" },
  { id: "type-top", name: "Worktop", kind: "worktop" },
  { id: "type-shower", name: "Shower", kind: "shower" },
];
const WORKTOP = {
  id: "req-1",
  name: "Worktop",
  room: "room-1",
  category: "type-top",
  category_name: "Worktop",
  category_kind: "worktop",
  group: "needs_decision",
  status: "options_available",
  alternatives: 1,
  chosen: [],
};

interface Query {
  params?: { query?: Record<string, unknown> };
}

let rooms: typeof ROOMS;
/** Path fragment -> errors to throw, one per call. */
let failures: Record<string, unknown[]>;

function failure(route: string): unknown {
  const match = Object.keys(failures).find((part) => route.endsWith(part));
  return match ? failures[match].shift() : undefined;
}

function setupApi(capabilities = ALL, role = "owner") {
  rooms = ROOMS.slice(0, 1);
  failures = {};
  getMock.mockImplementation(async (route: string, options?: Query) => {
    if (route === "/api/v1/projects/{id}/")
      return ok({
        id: "project-1",
        name: "House",
        currency: "EUR",
        price_basis: "inclusive",
        my_membership: { id: "m1", role, capabilities },
      });
    if (route.endsWith("/rooms/")) return page(rooms);
    if (route.endsWith("/categories/")) return page(TYPES);
    if (route.endsWith("/dashboard/")) return ok({ by_room: [] });
    if (route.endsWith("/room-items/"))
      return page(options?.params?.query?.room === "room-1" ? [WORKTOP] : []);
    if (route.endsWith("/requirements/{id}/")) return ok(WORKTOP);
    if (route.endsWith("/options/{id}/"))
      return ok({ id: "draft-1", name: "Mystery tap", description: "Nice", barcode: "" });
    if (route.endsWith("/suppliers/")) return page([{ id: "sup-1", name: "Acme Supplies" }]);
    if (route.endsWith("/visits/{id}/"))
      return ok({ id: "visit-1", options: ["old-option"], requirements: ["req-1"] });
    return page([]);
  });
  postMock.mockImplementation(async (route: string) => {
    const error = failure(route);
    if (error) throw error;
    if (route === ITEMS) return ok({ id: "req-new" });
    if (route === OPTIONS) return ok({ id: "option-1" });
    if (route.endsWith("/offers/")) return ok({ id: "offer-1" });
    return ok({ id: "x" });
  });
  patchMock.mockImplementation(async (route: string) => {
    const error = failure(route);
    if (error) throw error;
    return ok({ id: "x" });
  });
  uploadMock.mockImplementation(async () => {
    const error = failure("photo");
    if (error) throw error;
    return { id: "asset-1" };
  });
}

const posts = (ending: string) =>
  postMock.mock.calls.filter(([route]) => String(route).endsWith(ending));
const keyOf = (call: unknown[]) =>
  (call[1] as { headers: Record<string, string> }).headers["Idempotency-Key"];

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        <CaptureQueueProvider userId="user-1">{children}</CaptureQueueProvider>
      </ToastProvider>
    </QueryClientProvider>
  );
}

function showPage(start: AddStart = {}) {
  return render(<CapturePage projectId="project-1" start={start} />, { wrapper });
}

async function pick(label: string, option: RegExp) {
  if (screen.queryAllByRole("option").length === 0)
    fireEvent.click(await screen.findByLabelText(label));
  fireEvent.mouseDown(await screen.findByRole("option", { name: option }));
}
const pickRoom = (option = /Kitchen/) => pick("Room", option);
const pickType = (option = /Flooring/) => pick("Type", option);

const typeIn = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

async function addPhotos(count = 1) {
  const files = Array.from(
    { length: count },
    (_, index) =>
      new File([new Uint8Array([index])], `p${index}.jpg`, {
        type: "image/jpeg",
        lastModified: index,
      }),
  );
  fireEvent.change(await screen.findByLabelText("Choose photos"), { target: { files } });
  await screen.findAllByRole("button", { name: /^Remove photo/ });
}

async function save() {
  const button = await screen.findByRole("button", { name: /^Save/ });
  await waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(button);
}
const steps = () => postMock.mock.calls.map(([route]) => String(route).split("/").at(-2));

function queued(overrides: Partial<QueuedCapture> = {}): QueuedCapture {
  const id = overrides.id ?? newCaptureId();
  return {
    id,
    userId: "user-1",
    projectId: "project-1",
    createdAt: Date.now(),
    attempts: 1,
    nextAttemptAt: 0,
    problem: null,
    capture: {
      id,
      projectId: "project-1",
      visitId: "",
      photo: null,
      progress: newProgress(),
      fields: {
        name: "Queued tap",
        description: "",
        barcode: "",
        requirementId: "",
        supplierId: "",
        amount: "",
        currency: "EUR",
        taxBasis: "inclusive",
        capturedOn: "2026-12-26",
      },
    },
    ...overrides,
  };
}

beforeAll(() => {
  HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
  URL.createObjectURL = vi.fn(() => "blob:preview");
  URL.revokeObjectURL = vi.fn();
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false;
  };
});

beforeEach(() => {
  globalThis.indexedDB = new IDBFactory();
  setupApi();
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  ponyfillFormats.length = 0;
  ponyfillDetectMock.mockReset();
  delete (globalThis as unknown as { BarcodeDetector?: unknown }).BarcodeDetector;
});

describe("Phase 13 barcode scanner", () => {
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
});

describe("adding", () => {
  it("needs only a room and a type, and then plans the item", async () => {
    rooms = ROOMS;
    showPage();
    const button = (await screen.findByRole("button", { name: "Save" })) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    await pickRoom();
    expect(button.disabled).toBe(true);
    await pickType();
    await save();
    expect(await screen.findByText("Flooring added to Kitchen.")).toBeTruthy();
    expect(steps()).toEqual(["requirements"]);
    expect(posts("/requirements/")[0][1].body).toEqual({
      room: "room-1",
      category: "type-floor",
      quantity: "1",
    });
    expect(pushMock).toHaveBeenCalledWith("/projects/project-1/requirements/req-new");
  });

  it("offers only what the chosen room has or usually needs", async () => {
    rooms = ROOMS;
    showPage();
    await pickRoom();
    const list = await screen.findByRole("listbox");
    expect(within(list).getByRole("option", { name: /Worktop/ })).toBeTruthy();
    expect(within(list).queryByRole("option", { name: /Shower/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show all types" }));
    expect(await screen.findByRole("option", { name: /Shower/ })).toBeTruthy();
    // Another room starts over: the type belonged to the first one.
    await pickType(/Worktop/);
    await pick("Room", /Bathroom/);
    expect(screen.queryByRole("option", { name: /Worktop/ })).toBeNull();
  });

  it("makes the item, then the alternative with photos, store and price, each with its own key", async () => {
    showPage({ supplierId: "sup-1" });
    await addPhotos(2);
    await pickType();
    typeIn("Price (optional)", "120.50");
    await save();
    expect(await screen.findByText("Flooring saved in Kitchen.")).toBeTruthy();
    expect(steps()).toEqual(["requirements", "options", "offers", "prices"]);
    // No name typed: the server names it.
    expect(posts("/options/")[0][1].body).toEqual({
      description: "",
      barcode: "",
      requirement: "req-new",
    });
    expect(uploadMock).toHaveBeenCalledTimes(2);
    for (const call of uploadMock.mock.calls)
      expect(call[2]).toMatchObject({
        link_type: "product_option",
        link_id: "option-1",
        visibility: "internal",
      });
    expect(posts("/prices/")[0][1].body).toMatchObject({
      amount: "120.50",
      currency: "EUR",
      tax_basis: "inclusive",
    });
    const keys = [
      ...postMock.mock.calls.map(keyOf),
      ...uploadMock.mock.calls.map((call) => call[4]),
    ];
    expect(new Set(keys).size).toBe(6);
    expect(new Set(keys.map((key) => key.split(":")[0])).size).toBe(1);
  });

  it("adds to the item that is open, without asking room or type again", async () => {
    showPage({ itemId: "req-1" });
    expect((await screen.findByLabelText("Room")).textContent).toContain("Kitchen");
    expect((await screen.findByLabelText("Type")).textContent).toContain("Worktop");
    expect(await screen.findByLabelText("Alternative 2")).toBeTruthy();
    typeIn("Name (optional)", "Oak top");
    await save();
    await screen.findByText("Oak top saved in Kitchen.");
    expect(steps()).toEqual(["options"]);
    expect(posts("/options/")[0][1].body).toMatchObject({
      name: "Oak top",
      requirement: "req-1",
    });
  });

  it("can start a separate item of the same type", async () => {
    showPage({ itemId: "req-1" });
    fireEvent.click(await screen.findByLabelText("Separate item"));
    typeIn("Name of the item (optional)", "Island");
    await save();
    await waitFor(() => expect(posts("/requirements/")).toHaveLength(1));
    expect(posts("/requirements/")[0][1].body).toMatchObject({ name: "Island" });
  });

  it("lets only a photo wait for its type, and keeps its room", async () => {
    showPage();
    await screen.findByLabelText("Room");
    expect(screen.queryByRole("button", { name: "Choose the place later" })).toBeNull();
    await addPhotos();
    fireEvent.click(await screen.findByRole("button", { name: "Choose the place later" }));
    await screen.findByText("Photo saved under Photos, without a place.");
    expect(postMock).not.toHaveBeenCalled();
    expect(uploadMock.mock.calls[0][2]).toMatchObject({
      link_type: "room",
      link_id: "room-1",
      needs_place: true,
    });
  });

  it("gives a photo that is on the server its place, without a second upload", async () => {
    showPage({ roomId: "room-1", photo: { assetId: "asset-9" } });
    await screen.findByAltText("The photo to place");
    await pickType(/Worktop/);
    await save();
    await waitFor(() => expect(posts("/links/")).toHaveLength(1));
    expect(uploadMock).not.toHaveBeenCalled();
    expect(posts("/links/")[0][1]).toMatchObject({
      params: { path: { id: "asset-9" } },
      body: { target_type: "product_option", target_id: "option-1", needs_place: false },
    });
  });

  it("gives an alternative from an older version its item", async () => {
    showPage({ photo: { assetId: "", draftId: "draft-1", draftName: "Mystery tap" } });
    await pickType(/Worktop/);
    await save();
    await waitFor(() => expect(posts("/complete/")).toHaveLength(1));
    expect(posts("/complete/")[0][1].params.path.id).toBe("draft-1");
    expect(posts("/complete/")[0][1].body).toEqual({ requirement: "req-1" });
    expect(patchMock.mock.calls[0][1].body).toMatchObject({ name: "Mystery tap" });
    expect(posts("/options/")).toHaveLength(0);
  });

  it("sends photos of different things one by one, all for the chosen room", async () => {
    showPage();
    await addPhotos(3);
    fireEvent.click(await screen.findByLabelText("Different products"));
    expect(screen.queryByLabelText("Type")).toBeNull();
    await save();
    await screen.findByText(/^3 photos saved in Kitchen/);
    expect(uploadMock).toHaveBeenCalledTimes(3);
    for (const call of uploadMock.mock.calls)
      expect(call[2]).toMatchObject({ link_id: "room-1", needs_place: true });
    expect(posts("/requirements/")).toHaveLength(0);
  });

  it("adds to its visit without dropping what is there", async () => {
    render(
      <AddForm
        projectId="project-1"
        start={{ visitId: "visit-1", supplierId: "sup-1" }}
        onSaved={() => {}}
      />,
      { wrapper },
    );
    await pickType();
    // The visit fixes the store.
    expect(screen.queryByLabelText("Store (optional)")).toBeNull();
    typeIn("Name (optional)", "Oak tap");
    await save();
    await waitFor(() => expect(patchMock).toHaveBeenCalled());
    expect(patchMock.mock.calls.at(-1)?.[1].body).toEqual({
      options: ["old-option", "option-1"],
      requirements: ["req-1", "req-new"],
    });
  });

  it("can add the store of a price on the way, and saves only the store then", async () => {
    showPage();
    await pickType();
    fireEvent.click(await screen.findByRole("button", { name: "Store (optional)" }));
    fireEvent.click(await screen.findByRole("button", { name: "Add a store" }));
    const sheet = within(await screen.findByRole("dialog", { name: "Add store" }));
    fireEvent.change(sheet.getByLabelText("Store name"), { target: { value: "Tile Depot" } });
    postMock.mockResolvedValueOnce(ok({ id: "sup-1", name: "Acme Supplies" }));
    fireEvent.click(sheet.getByRole("button", { name: "Add store" }));
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Store (optional)" }).textContent,
      ).toContain("Acme Supplies"),
    );
    expect(steps()).toEqual(["suppliers"]);
  });

  it("rejects a wrong barcode and a price without a store before sending anything", async () => {
    showPage();
    await pickType();
    typeIn("Barcode (optional)", "5901234123450");
    typeIn("Price (optional)", "5");
    await save();
    expect(await screen.findByText("Choose the store this price is from.")).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
  });

  it("shows a server refusal in the form, and a corrected save continues the same one", async () => {
    failures["/prices/"] = [rejected(400, { amount: ["Too many decimals."] })];
    showPage({ supplierId: "sup-1" });
    await pickType();
    typeIn("Name (optional)", "Oak tap");
    typeIn("Price (optional)", "5");
    await save();
    expect(await screen.findByText("Too many decimals.")).toBeTruthy();
    expect(await listQueued("user-1")).toEqual([]);
    typeIn("Name (optional)", "Better tap");
    await save();
    expect(await screen.findByText("Better tap saved in Kitchen.")).toBeTruthy();
    expect(posts("/requirements/")).toHaveLength(1);
    expect(posts("/options/")).toHaveLength(1);
    expect(posts("/offers/")).toHaveLength(1);
    expect(posts("/prices/")).toHaveLength(2);
    expect(keyOf(posts("/prices/")[0])).not.toBe(keyOf(posts("/prices/")[1]));
    expect(patchMock.mock.calls[0][1].body.name).toBe("Better tap");
  });

  it("is closed to external members and fires no other request", async () => {
    setupApi(["project.view"], "builder");
    showPage();
    expect(await screen.findByText("Your role cannot add anything.")).toBeTruthy();
    expect(getMock.mock.calls.map(([route]) => route)).toEqual(["/api/v1/projects/{id}/"]);
  });
});

describe("waiting on the device", () => {
  /** A named alternative of the worktop that exists already. */
  async function enterTap() {
    await pickType(/Worktop/);
    typeIn("Name (optional)", "Oak tap");
  }

  it("keeps it when the connection fails, then uploads it once with the same key", async () => {
    failures["/options/"] = [OFFLINE];
    showPage();
    await enterTap();
    await save();
    expect(
      await screen.findByText(
        "Kitchen, Worktop is saved on this device. Uploading when connection returns.",
      ),
    ).toBeTruthy();
    expect(await screen.findByText("1 waiting to upload")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retry Oak tap" }));
    await waitFor(() =>
      expect(screen.queryByText("1 waiting to upload")).toBeNull(),
    );
    expect(posts("/options/")).toHaveLength(2);
    expect(keyOf(posts("/options/")[0])).toBe(keyOf(posts("/options/")[1]));
    expect(await listQueued("user-1")).toEqual([]);
  });

  it("continues after the last confirmed step when the photo failed", async () => {
    failures.photo = [new Error("Upload failed.")];
    showPage();
    await addPhotos();
    await enterTap();
    await save();
    fireEvent.click(await screen.findByRole("button", { name: "Retry Oak tap" }));
    await waitFor(() => expect(uploadMock).toHaveBeenCalledTimes(2));
    expect(posts("/options/")).toHaveLength(1);
    expect(uploadMock.mock.calls[0][4]).toBe(uploadMock.mock.calls[1][4]);
  });

  it("uploads by itself when the app is opened again", async () => {
    await addQueued(queued());
    showPage();
    await waitFor(() => expect(posts("/options/")).toHaveLength(1));
    await waitFor(async () => expect(await listQueued("user-1")).toEqual([]));
  });

  it("sends what the version before kept with exactly the same requests and keys", async () => {
    const kept = queued();
    kept.capture.fields = {
      ...kept.capture.fields,
      requirementId: "req-1",
      supplierId: "sup-1",
      amount: "5",
    };
    kept.capture.photo = new Blob([new Uint8Array([1])], { type: "image/jpeg" });
    // Half sent when the app was updated.
    kept.capture.progress.optionId = "option-1";
    await addQueued(kept);
    showPage();
    await waitFor(() => expect(posts("/complete/")).toHaveLength(1));
    expect(steps()).toEqual(["offers", "prices", "complete"]);
    expect(postMock.mock.calls.map(keyOf)).toEqual(
      ["offer", "price", "complete"].map((step) => `${kept.id}:${step}`),
    );
    expect(uploadMock.mock.calls[0][4]).toBe(`${kept.id}:photo`);
    const fresh = queued();
    await addQueued(fresh);
    window.dispatchEvent(new Event("online"));
    await waitFor(() => expect(posts("/options/")).toHaveLength(1));
    expect(posts("/options/")[0][1].body).toEqual({
      name: "Queued tap",
      description: "",
      barcode: "",
      is_draft: true,
    });
    expect(keyOf(posts("/options/")[0])).toBe(`${fresh.id}:product`);
  });

  it("stops at a refusal and says so instead of repeating it", async () => {
    failures["/options/"] = [rejected(400)];
    await addQueued(queued());
    showPage();
    expect(await screen.findByText("Refused with 400.")).toBeTruthy();
    window.dispatchEvent(new Event("online"));
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(posts("/options/")).toHaveLength(1);
  });

  it("does not try the next one while the connection is down", async () => {
    failures["/options/"] = [OFFLINE];
    await addQueued(queued({ createdAt: Date.now() - 2 }));
    await addQueued(queued({ createdAt: Date.now() - 1 }));
    showPage();
    await screen.findByText("2 waiting to upload");
    await waitFor(async () =>
      expect((await listQueued("user-1"))[0].attempts).toBe(2),
    );
    expect(posts("/options/")).toHaveLength(1);
  });

  it("never shows or sends another user's work", async () => {
    await addQueued(queued({ userId: "user-2" }));
    showPage();
    await screen.findByLabelText("Type");
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByText(/waiting to upload/)).toBeNull();
    expect(postMock).not.toHaveBeenCalled();
    expect(await listQueued("user-2")).toHaveLength(1);
  });

  it("asks before it uploads something older than 7 days", async () => {
    await addQueued(queued({ createdAt: Date.now() - MAX_AGE_MS - 1000 }));
    showPage();
    expect(await screen.findByText(/more than 7 days/)).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Retry Queued tap" }));
    await waitFor(() => expect(posts("/options/")).toHaveLength(1));
  });

  it("discards only after confirmation", async () => {
    await addQueued(queued({ problem: "Refused." }));
    showPage();
    fireEvent.click(await screen.findByRole("button", { name: "Discard Queued tap" }));
    expect(await listQueued("user-1")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Discard" }));
    await waitFor(async () => expect(await listQueued("user-1")).toEqual([]));
  });

  it("is limited in number and size, and ignores damaged records", async () => {
    for (let index = 0; index < MAX_ITEMS; index += 1) await addQueued(queued());
    await expect(addQueued(queued())).rejects.toBeInstanceOf(QueueFullError);
    // Limits count per project.
    const big = queued({ projectId: "project-2" });
    big.capture.photo = { size: MAX_BYTES + 1 } as Blob;
    await expect(addQueued(big)).rejects.toBeInstanceOf(QueueFullError);
    await putQueued({ id: "broken", userId: "user-1" } as QueuedCapture);
    expect(await listQueued("user-1")).toHaveLength(MAX_ITEMS);
  });

  it("keeps what was entered when the device cannot store it", async () => {
    globalThis.indexedDB = undefined as unknown as IDBFactory;
    failures["/options/"] = [OFFLINE];
    showPage();
    await enterTap();
    await save();
    expect(await screen.findByText(/^Not saved:/)).toBeTruthy();
    expect((screen.getByLabelText("Name (optional)") as HTMLInputElement).value).toBe("Oak tap");
  });

  it("waits longer after each failure, up to five minutes", () => {
    expect([1, 2, 3, 20].map(retryDelay)).toEqual([5_000, 10_000, 20_000, 300_000]);
  });
});

describe("signing out with unsent work", () => {
  function SignOut({ onAnswer }: { onAnswer: (answer: boolean) => void }) {
    const { confirmSignOut, signOutDialog } = useSignOutGuard();
    const { items } = useCaptureQueue();
    return (
      <>
        <p>{items.length} waiting</p>
        <button onClick={() => void confirmSignOut().then(onAnswer)}>Leave</button>
        {signOutDialog}
      </>
    );
  }

  it("asks first, and removes them only when confirmed", async () => {
    await addQueued(queued({ problem: "Refused." }));
    const onAnswer = vi.fn();
    render(<SignOut onAnswer={onAnswer} />, { wrapper });
    await screen.findByText("1 waiting");
    fireEvent.click(screen.getByText("Leave"));
    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(onAnswer).toHaveBeenLastCalledWith(false));
    expect(await listQueued("user-1")).toHaveLength(1);
    fireEvent.click(screen.getByText("Leave"));
    fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(onAnswer).toHaveBeenLastCalledWith(true));
    expect(await listQueued("user-1")).toEqual([]);
  });

  it("does not ask when nothing is waiting", async () => {
    const onAnswer = vi.fn();
    render(<SignOut onAnswer={onAnswer} />, { wrapper });
    fireEvent.click(screen.getByText("Leave"));
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith(true));
  });
});
