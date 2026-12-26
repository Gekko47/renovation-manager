import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { IDBFactory } from "fake-indexeddb";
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

vi.mock("@/features/media/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/media/api")>();
  return { ...actual, uploadAssetXhr: uploadMock };
});

// jsdom cannot decode images; resizing is covered by the browser journey.
vi.mock("@/features/capture/photo", () => ({
  PHOTO_ACCEPT: "image/jpeg",
  preparePhoto: async (file: File) => file,
}));

import { ToastProvider } from "@/components/ui/toast";
import {
  CaptureForm,
  CapturePage,
  CaptureQueueProvider,
  useCaptureQueue,
  useSignOutGuard,
  type CaptureContext,
} from "@/features/capture";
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

let drafts: Record<string, unknown>[];
/** Path fragment -> errors to throw, one per call. */
let failures: Record<string, unknown[]>;

function failure(route: string): unknown {
  const match = Object.keys(failures).find((part) => route.endsWith(part));
  return match ? failures[match].shift() : undefined;
}

function setupApi(capabilities = ALL, role = "owner") {
  drafts = [];
  failures = {};
  getMock.mockImplementation(async (route: string) => {
    if (route === "/api/v1/projects/{id}/")
      return ok({
        id: "project-1",
        name: "House",
        currency: "EUR",
        price_basis: "inclusive",
        my_membership: { id: "m1", role, capabilities },
      });
    if (route === OPTIONS) return page(drafts);
    if (route.endsWith("/rooms/")) return page([{ id: "room-1", name: "Kitchen" }]);
    if (route.endsWith("/requirements/"))
      return page([
        { id: "req-1", name: "Worktop", room: "room-1", status: "researching" },
        { id: "req-2", name: "Basin", room: null, status: "researching" },
      ]);
    if (route.endsWith("/suppliers/")) return page([{ id: "sup-1", name: "Acme Supplies" }]);
    if (route.endsWith("/visits/{id}/"))
      return ok({ id: "visit-1", options: ["old-option"], requirements: ["req-1"] });
    return page([]);
  });
  postMock.mockImplementation(async (route: string) => {
    const error = failure(route);
    if (error) throw error;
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

function showPage(context: CaptureContext = {}) {
  return render(<CapturePage projectId="project-1" context={context} />, { wrapper });
}

async function enterName(value = "Oak tap") {
  fireEvent.change(await screen.findByLabelText("Product name"), { target: { value } });
}

const save = () => fireEvent.click(screen.getByRole("button", { name: "Save" }));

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

describe("adding a product", () => {
  it("sends product, photo, store, price and item in order, each with its own key", async () => {
    showPage({ requirementId: "req-1", supplierId: "sup-1" });
    await enterName();
    const photo = new File([new Uint8Array([1])], "p.jpg", { type: "image/jpeg" });
    fireEvent.change(screen.getByLabelText("Choose photo"), { target: { files: [photo] } });
    expect(await screen.findByAltText("Selected photo")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Price (optional)"), {
      target: { value: "120.50" },
    });
    save();
    expect(await screen.findByText("Saved Oak tap.")).toBeTruthy();

    expect(postMock.mock.calls.map(([route]) => String(route).split("/").at(-2))).toEqual([
      "options",
      "offers",
      "prices",
      "complete",
    ]);
    expect(posts("/options/")[0][1].body).toEqual({
      name: "Oak tap",
      description: "",
      barcode: "",
      is_draft: true,
    });
    expect(uploadMock.mock.calls[0][2]).toMatchObject({
      link_type: "product_option",
      link_id: "option-1",
      visibility: "internal",
    });
    expect(posts("/prices/")[0][1].body).toMatchObject({
      amount: "120.50",
      currency: "EUR",
      tax_basis: "inclusive",
    });
    expect(posts("/complete/")[0][1].body).toEqual({ requirement: "req-1" });
    const keys = [...postMock.mock.calls.map(keyOf), uploadMock.mock.calls[0][4]];
    expect(new Set(keys).size).toBe(5);
    expect(new Set(keys.map((key) => key.split(":")[0])).size).toBe(1);
    // Ready for the next one, for the same item and store.
    expect((screen.getByLabelText("Product name") as HTMLInputElement).value).toBe("");
    expect(screen.getByLabelText("For which item?").textContent).toContain("Worktop");
    expect(screen.getByLabelText("Store (optional)").textContent).toContain("Acme Supplies");
  });

  it("only needs a name, and offers to choose the item later", async () => {
    drafts = [{ id: "draft-1", name: "Mystery tap", description: "Nice", barcode: "" }];
    showPage();
    await enterName();
    save();
    await screen.findByText("Saved Oak tap.");
    expect(postMock).toHaveBeenCalledTimes(1);

    fireEvent.click(
      await screen.findByRole("button", { name: "Choose item for Mystery tap" }),
    );
    const sheet = await screen.findByRole("dialog", { name: "Mystery tap" });
    fireEvent.click(await within(sheet).findByLabelText("For which item?"));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Worktop/ }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(posts("/complete/")).toHaveLength(1));
    expect(posts("/complete/")[0][1].params.path.id).toBe("draft-1");
    expect(patchMock.mock.calls[0][1].body).toMatchObject({ name: "Mystery tap" });
    expect(posts("/options/")).toHaveLength(1);
  });

  it("adds the product to its visit without dropping what is there", async () => {
    render(
      <CaptureForm
        projectId="project-1"
        context={{ visitId: "visit-1", supplierId: "sup-1", visitItemIds: ["req-1"] }}
      />,
      { wrapper },
    );
    await enterName();
    expect(screen.queryByLabelText("Store (optional)")).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: "Another item" }));
    fireEvent.click(screen.getByLabelText("For which item?"));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Basin/ }));
    save();
    await screen.findByText("Saved Oak tap.");
    expect(patchMock.mock.calls.at(-1)?.[1].body).toEqual({
      options: ["old-option", "option-1"],
      requirements: ["req-1", "req-2"],
    });
  });

  it("rejects a wrong barcode and a price without a store before sending anything", async () => {
    showPage();
    await enterName();
    fireEvent.change(screen.getByLabelText("Barcode (optional)"), {
      target: { value: "5901234123450" },
    });
    fireEvent.change(screen.getByLabelText("Price (optional)"), { target: { value: "5" } });
    save();
    expect(await screen.findByText("Choose the store this price is from.")).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
  });

  it("shows a server refusal in the form, and a corrected save continues the same product", async () => {
    failures["/prices/"] = [rejected(400, { amount: ["Too many decimals."] })];
    showPage({ supplierId: "sup-1" });
    await enterName();
    fireEvent.change(screen.getByLabelText("Price (optional)"), { target: { value: "5" } });
    save();
    expect(await screen.findByText("Too many decimals.")).toBeTruthy();
    expect(await listQueued("user-1")).toEqual([]);
    await enterName("Better tap");
    save();
    expect(await screen.findByText("Saved Better tap.")).toBeTruthy();
    expect(posts("/options/")).toHaveLength(1);
    expect(posts("/offers/")).toHaveLength(1);
    expect(posts("/prices/")).toHaveLength(2);
    expect(keyOf(posts("/prices/")[0])).not.toBe(keyOf(posts("/prices/")[1]));
    expect(patchMock.mock.calls[0][1].body.name).toBe("Better tap");
  });

  it("is closed to external members and fires no other request", async () => {
    setupApi(["project.view"], "builder");
    showPage();
    expect(await screen.findByText("Your role cannot add products.")).toBeTruthy();
    expect(getMock.mock.calls.map(([route]) => route)).toEqual(["/api/v1/projects/{id}/"]);
  });
});

describe("products waiting on the device", () => {
  it("keeps a product when the connection fails, then uploads it once with the same key", async () => {
    failures["/options/"] = [OFFLINE];
    showPage();
    await enterName();
    save();
    expect(
      await screen.findByText(
        "Oak tap is saved on this device. Uploading when connection returns.",
      ),
    ).toBeTruthy();
    expect(await screen.findByText("1 product waiting to upload")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retry Oak tap" }));
    await waitFor(() =>
      expect(screen.queryByText("1 product waiting to upload")).toBeNull(),
    );
    expect(posts("/options/")).toHaveLength(2);
    expect(keyOf(posts("/options/")[0])).toBe(keyOf(posts("/options/")[1]));
    expect(await listQueued("user-1")).toEqual([]);
  });

  it("continues after the last confirmed step when the photo failed", async () => {
    failures.photo = [new Error("Upload failed.")];
    showPage();
    await enterName();
    const photo = new File([new Uint8Array([1])], "p.jpg", { type: "image/jpeg" });
    fireEvent.change(screen.getByLabelText("Choose photo"), { target: { files: [photo] } });
    await screen.findByAltText("Selected photo");
    save();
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

  it("stops at a refusal and says so instead of repeating it", async () => {
    failures["/options/"] = [rejected(400)];
    await addQueued(queued());
    showPage();
    expect(await screen.findByText("Refused with 400.")).toBeTruthy();
    window.dispatchEvent(new Event("online"));
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(posts("/options/")).toHaveLength(1);
  });

  it("does not try the next product while the connection is down", async () => {
    failures["/options/"] = [OFFLINE];
    await addQueued(queued({ createdAt: Date.now() - 2 }));
    await addQueued(queued({ createdAt: Date.now() - 1 }));
    showPage();
    await screen.findByText("2 products waiting to upload");
    await waitFor(async () =>
      expect((await listQueued("user-1"))[0].attempts).toBe(2),
    );
    expect(posts("/options/")).toHaveLength(1);
  });

  it("never shows or sends another user's products", async () => {
    await addQueued(queued({ userId: "user-2" }));
    showPage();
    await screen.findByLabelText("Product name");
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
    await enterName();
    save();
    expect(await screen.findByText(/^Not saved:/)).toBeTruthy();
    expect((screen.getByLabelText("Product name") as HTMLInputElement).value).toBe("Oak tap");
  });

  it("waits longer after each failure, up to five minutes", () => {
    expect([1, 2, 3, 20].map(retryDelay)).toEqual([5_000, 10_000, 20_000, 300_000]);
  });
});

describe("signing out with unsent products", () => {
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
