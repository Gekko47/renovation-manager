import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, api: { GET: getMock, POST: postMock, PATCH: vi.fn(), DELETE: vi.fn() } };
});

import { ToastProvider } from "@/components/ui/toast";
import { SortPhotos } from "@/features/sorting";
import type { Category } from "@/features/requirements";
import type { SortGroup } from "@/features/sorting/api";
import { inOrder } from "@/features/media/components/photo-picker";
import { firstChoice, hasPlace, toPlacement } from "@/features/sorting/placement";

const LIST = "/api/v1/projects/{project_id}/sort-photos/";
const PLACE = `${LIST}place/`;
const DISMISS = `${LIST}dismiss/`;

const ok = (data: unknown) => ({ data, error: undefined, response: { ok: true, status: 200 } });

const FLOOR = {
  requirement: "floor",
  item_name: "Flooring",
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
  category_kind: "flooring",
  room: "hall",
  supplier: "store",
  places: [FLOOR],
  ...update,
});

let list: { waiting: number; groups: SortGroup[] };

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  list = { waiting: 0, groups: [] };
  postMock.mockResolvedValue(ok({ id: "x" }));
  getMock.mockImplementation(async (route: string) => {
    if (route === "/api/v1/auth/me/") return ok({ id: "u", features: { ocr_import: true } });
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
    if (route.endsWith("/rooms/"))
      return ok({ count: 1, results: [{ id: "hall", name: "Hall", room_type: "hallway" }] });
    if (route.endsWith("/categories/"))
      return ok({ count: 1, results: [{ id: "type-paint", name: "Paint", kind: "paint" }] });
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

  it("leaves the price out without a store", () => {
    const start = group({ supplier: null });
    expect(toPlacement(start, firstChoice(start, "GBP"))).not.toHaveProperty("amount");
  });

  it("proposes a new item of the type that was read, but only in the chosen room", () => {
    const types = [
      { id: "type-paint", kind: "paint" },
      { id: "type-floor", kind: "flooring" },
    ] as Category[];
    const start = group({ places: [] });
    const choice = firstChoice(start, "GBP", "", types);
    expect(hasPlace(choice)).toBe(true);
    expect(toPlacement(start, choice)).toMatchObject({ room: "hall", category: "type-floor" });
    expect(hasPlace(firstChoice(group({ places: [], room: null }), "GBP", "", types))).toBe(
      false,
    );
  });
});

describe("photos from the gallery", () => {
  it("are put in the order they were taken", () => {
    const file = (name: string, lastModified: number) => new File(["x"], name, { lastModified });
    const files = [file("b10.jpg", 2_000), file("b9.jpg", 2_000), file("a.jpg", 1_000)];
    expect(inOrder(files).map(({ name }) => name)).toEqual(["a.jpg", "b9.jpg", "b10.jpg"]);
  });
});

describe("photos to sort", () => {
  it("saves everything that fits together with one button", async () => {
    list.groups = [group({}), group({ id: "g2", question: "place", values: { name: "Lamp" } })];
    show(<SortPhotos projectId="project-1" />);
    expect(await screen.findByText(/New for Flooring, Hall/)).toBeTruthy();
    expect(screen.getByText(/Perhaps Flooring, Hall/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Save 1 alternative" }));
    await waitFor(() => expect(posted(PLACE)).toHaveLength(1));
    const { placements } = posted(PLACE)[0].body;
    expect(placements).toHaveLength(1);
    expect(placements[0].name).toBe("Harbour Oak");
  });

  it("warns before prices are lost for want of a store", async () => {
    list.groups = [group({ supplier: null })];
    show(<SortPhotos projectId="project-1" />);
    expect(await screen.findByText(/Without a store, the prices are not saved/)).toBeTruthy();
    expect(screen.getByLabelText("Store")).toBeTruthy();
  });

  it("asks about each thing in a photo of several", async () => {
    const photo = { photo: "p1", index: 1, asset: "a1", products_on_photo: 2 };
    const wall = { ...FLOOR, requirement: "wall", item_name: "Kitchen wall" };
    list.groups = [group({ question: "several_products", photos: [photo], places: [FLOOR, wall] })];
    show(<SortPhotos projectId="project-1" />);
    expect(await screen.findByText(/One of 2 things in this photo/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Choose Harbour Oak" }));
    const sheet = await screen.findByRole("dialog");
    const places = within(sheet).getAllByRole("radio");
    expect(places.map((radio) => (radio as HTMLInputElement).value)).toEqual([
      "floor:",
      "wall:",
      "else",
    ]);
    fireEvent.click(places[1]);
    fireEvent.click(within(sheet).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(posted(PLACE)).toHaveLength(1));
    expect(posted(PLACE)[0].body.placements[0]).toMatchObject({
      photos: [{ photo: "p1", index: 1 }],
      requirement: "wall",
    });
  });

  it("takes a photo out, and a name is not needed", async () => {
    const photos = ["p1", "p2"].map((photo) => ({
      photo,
      index: 0,
      asset: photo,
      products_on_photo: 1,
    }));
    list.groups = [group({ question: "same_product", photos, values: {} })];
    show(<SortPhotos projectId="project-1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Choose No name read" }));
    const sheet = await screen.findByRole("dialog");
    fireEvent.click(within(sheet).getByRole("button", { name: "Take out photo 1" }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Save" }));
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

describe("choosing somewhere else", () => {
  it("asks room and type, and cannot be saved without both", async () => {
    list.groups = [group({ question: "place", places: [], room: null })];
    show(<SortPhotos projectId="project-1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Choose Harbour Oak" }));
    const sheet = await screen.findByRole("dialog");
    const save = within(sheet).getByRole("button", { name: "Save" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.click(within(sheet).getByLabelText("Room"));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Hall/ }));
    expect(save.disabled).toBe(true);
    fireEvent.click(within(sheet).getByLabelText("Type"));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Paint/ }));
    await waitFor(() => expect(save.disabled).toBe(false));
    fireEvent.click(save);
    await waitFor(() => expect(posted(PLACE)).toHaveLength(1));
    expect(posted(PLACE)[0].body.placements[0]).toMatchObject({
      room: "hall",
      category: "type-paint",
      name: "Harbour Oak",
    });
  });

  it("shows only the photos of the chosen room", async () => {
    list.groups = [group({}), group({ id: "g2", room: "bath", values: { name: "Tile" } })];
    show(<SortPhotos projectId="project-1" roomId="bath" />);
    expect(await screen.findByText("Tile")).toBeTruthy();
    expect(screen.queryByText("Harbour Oak")).toBeNull();
  });
});
