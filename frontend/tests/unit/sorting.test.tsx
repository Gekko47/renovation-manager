import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock, uploadMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  uploadMock: vi.fn(),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, api: { GET: getMock, POST: postMock, PATCH: vi.fn(), DELETE: vi.fn() } };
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
import { CapturePage } from "@/features/capture/components/capture-page";
import { SortPhotos } from "@/features/sorting";
import type { SortGroup } from "@/features/sorting/api";
import { inOrder } from "@/features/sorting/components/photo-adder";
import { firstChoice, toPlacement } from "@/features/sorting/placement";

const LIST = "/api/v1/projects/{project_id}/sort-photos/";
const PLACE = `${LIST}place/`;
const DISMISS = `${LIST}dismiss/`;

const ok = (data: unknown) => ({ data, error: undefined, response: { ok: true, status: 200 } });

const FLOOR = {
  requirement: "floor",
  item_name: "Hall floor",
  room_name: "Hall",
  option: null,
  option_name: "",
  reason: "Flooring",
};
const group = (update: Partial<SortGroup>): SortGroup => ({
  id: "g1",
  photos: [{ photo: "p1", index: 0, asset: "a1", products_on_photo: 1 }],
  question: "",
  values: { name: "Harbour Oak", amount: "23.99", currency: "EUR", sku: "HO-1" },
  names: ["Harbour Oak"],
  prices: ["23.99"],
  kind: "flooring",
  supplier: "store",
  places: [FLOOR],
  ...update,
});

let enabled: boolean;
let list: { waiting: number; groups: SortGroup[] };

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  enabled = true;
  list = { waiting: 0, groups: [] };
  uploadMock.mockImplementation(async (_project: string, file: File) => ({ id: `up-${file.size}` }));
  postMock.mockResolvedValue(ok({ id: "x" }));
  getMock.mockImplementation(async (route: string) => {
    if (route === "/api/v1/auth/me/") return ok({ id: "u", features: { ocr_import: enabled } });
    if (route === "/api/v1/projects/{id}/")
      return ok({
        id: "project-1",
        currency: "EUR",
        price_basis: "inclusive",
        my_membership: {
          id: "m1",
          role: "owner",
          capabilities: ["project.view", "catalog.write", "media.upload", "prices.view"],
        },
      });
    if (route === LIST) return ok(list);
    return ok({ count: 0, next: null, previous: null, results: [] });
  });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function show(page: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>{page}</ToastProvider>
    </QueryClientProvider>,
  );
}

const posted = (route: string) =>
  postMock.mock.calls.filter(([url]) => url === route).map(([, request]) => request);

describe("what is saved for one product", () => {
  it("keeps the label's details for a new alternative", () => {
    const start = group({});
    expect(toPlacement(start, firstChoice(start, "GBP"))).toEqual({
      photos: [{ photo: "p1", index: 0 }],
      requirement: "floor",
      name: "Harbour Oak",
      sku: "HO-1",
      amount: "23.99",
      currency: "EUR",
      supplier: "store",
    });
  });

  it("only adds photos and a price to an existing alternative", () => {
    const start = group({ places: [{ ...FLOOR, option: "oak", option_name: "Oak" }] });
    const sent = toPlacement(start, firstChoice(start, "GBP"));
    expect(sent.option).toBe("oak");
    expect(sent).not.toHaveProperty("name");
    expect(sent).not.toHaveProperty("requirement");
  });

  it("leaves the price out without a store, and the item out when undecided", () => {
    const start = group({ supplier: null, places: [] });
    const sent = toPlacement(start, firstChoice(start, "GBP"));
    expect(sent).not.toHaveProperty("amount");
    expect(sent.requirement).toBeNull();
  });
});

describe("adding many photos", () => {
  it("sends them in the order they were taken", async () => {
    const file = (name: string, size: number, lastModified: number) =>
      new File(["x".repeat(size)], name, { type: "image/jpeg", lastModified });
    const files = [file("b10.jpg", 3, 2_000), file("b9.jpg", 2, 2_000), file("a.jpg", 1, 1_000)];
    expect(inOrder(files).map(({ name }) => name)).toEqual(["a.jpg", "b9.jpg", "b10.jpg"]);

    show(<SortPhotos projectId="project-1" supplierId="store" />);
    fireEvent.change(screen.getByLabelText("Choose photos"), { target: { files } });
    await waitFor(() => expect(posted(LIST)).toHaveLength(3));
    expect(posted(LIST).map(({ body }) => body)).toEqual([
      { asset: "up-1", supplier: "store", requirement: null, taken_at: "1970-01-01T00:00:01.000Z" },
      { asset: "up-2", supplier: "store", requirement: null, taken_at: "1970-01-01T00:00:02.000Z" },
      { asset: "up-3", supplier: "store", requirement: null, taken_at: "1970-01-01T00:00:02.000Z" },
    ]);
    const keys = posted(LIST).map(({ headers }) => headers["Idempotency-Key"]);
    expect(new Set(keys).size).toBe(3);
    await screen.findByText(/Photos added/);
  });

  it("names a photo that cannot be used and still sends the others", async () => {
    uploadMock.mockRejectedValueOnce(new Error("No answer from the server."));
    show(<SortPhotos projectId="project-1" />);
    const file = (name: string) => new File(["x"], name, { lastModified: 1 });
    fireEvent.change(screen.getByLabelText("Choose photos"), {
      target: { files: [file("a.jpg"), file("b.jpg")] },
    });
    // This page has no device queue here, so the first photo cannot be kept.
    expect((await screen.findByRole("alert")).textContent).toContain("a.jpg");
    await waitFor(() => expect(posted(LIST)).toHaveLength(1));
  });
});

describe("photos to sort", () => {
  it("saves everything that fits together with one button", async () => {
    list.groups = [group({}), group({ id: "g2", question: "place", values: { name: "Lamp" } })];
    show(<SortPhotos projectId="project-1" />);
    expect(await screen.findByText(/New in Hall floor, Hall/)).toBeTruthy();
    expect(screen.getByText(/Perhaps Hall floor, Hall/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Save 1 product" }));
    await waitFor(() => expect(posted(PLACE)).toHaveLength(1));
    const { placements } = posted(PLACE)[0].body;
    expect(placements).toHaveLength(1);
    expect(placements[0].name).toBe("Harbour Oak");
  });

  it("warns before prices are lost for want of a store", async () => {
    list.groups = [group({ supplier: null })];
    show(<SortPhotos projectId="project-1" />);
    expect(await screen.findByText(/Choose the store above/)).toBeTruthy();
  });

  it("asks about each product in a photo of several", async () => {
    const photo = { photo: "p1", index: 1, asset: "a1", products_on_photo: 2 };
    const wall = { ...FLOOR, requirement: "wall", item_name: "Kitchen wall" };
    list.groups = [group({ question: "several_products", photos: [photo], places: [FLOOR, wall] })];
    show(<SortPhotos projectId="project-1" />);
    expect(await screen.findByText(/One of 2 products in this photo/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Choose Harbour Oak" }));
    const sheet = await screen.findByRole("dialog");
    const places = within(sheet).getAllByRole("radio");
    expect(places.map((radio) => (radio as HTMLInputElement).value)).toEqual(["floor:", "wall:"]);
    fireEvent.click(places[1]);
    fireEvent.click(within(sheet).getByRole("button", { name: "Save product" }));
    await waitFor(() => expect(posted(PLACE)).toHaveLength(1));
    expect(posted(PLACE)[0].body.placements[0]).toMatchObject({
      photos: [{ photo: "p1", index: 1 }],
      requirement: "wall",
    });
  });

  it("takes a photo out of a product and needs a name", async () => {
    const photos = ["p1", "p2"].map((photo) => ({
      photo,
      index: 0,
      asset: photo,
      products_on_photo: 1,
    }));
    list.groups = [group({ question: "same_product", photos, values: {} })];
    show(<SortPhotos projectId="project-1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Choose Unknown product" }));
    const sheet = await screen.findByRole("dialog");
    fireEvent.click(within(sheet).getByRole("button", { name: "Take out photo 1" }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Save product" }));
    expect(await within(sheet).findByText("Enter a name.")).toBeTruthy();
    expect(posted(PLACE)).toHaveLength(0);
    fireEvent.change(within(sheet).getByLabelText("Product name"), { target: { value: "Oak" } });
    fireEvent.click(within(sheet).getByRole("button", { name: "Save product" }));
    await waitFor(() => expect(posted(PLACE)).toHaveLength(1));
    expect(posted(PLACE)[0].body.placements[0].photos).toEqual([{ photo: "p2", index: 0 }]);
  });

  it("removes a photo from the list only after asking", async () => {
    list.groups = [group({ question: "place" })];
    show(<SortPhotos projectId="project-1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Choose Harbour Oak" }));
    fireEvent.click(await screen.findByRole("button", { name: "Remove this photo from the list" }));
    expect(posted(DISMISS)).toHaveLength(0);
    fireEvent.click(await screen.findByRole("button", { name: "Remove" }));
    await waitFor(() => expect(posted(DISMISS)).toHaveLength(1));
    expect(posted(DISMISS)[0].body).toEqual({ photos: ["p1"] });
  });
});

describe("the Add product page", () => {
  it("offers many photos only where photos can be read", async () => {
    show(<CapturePage projectId="project-1" context={{}} manyPhotos />);
    expect(await screen.findByRole("tab", { name: "Many photos", selected: true })).toBeTruthy();
    expect(screen.getByLabelText("Choose photos")).toBeTruthy();
    cleanup();
    enabled = false;
    show(<CapturePage projectId="project-1" context={{}} manyPhotos />);
    expect(await screen.findByLabelText("Product name")).toBeTruthy();
    expect(screen.queryByRole("tab")).toBeNull();
  });
});
