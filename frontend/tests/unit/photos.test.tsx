import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const { getMock, deleteMock, replaceMock, query } = vi.hoisted(() => ({
  getMock: vi.fn(),
  deleteMock: vi.fn(),
  replaceMock: vi.fn(),
  query: { current: "" },
}));

const router = { push: vi.fn(), replace: replaceMock };
vi.mock("next/navigation", () => ({
  usePathname: () => "/projects/p1/files",
  useRouter: () => router,
  useSearchParams: () => new URLSearchParams(query.current),
}));
vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: vi.fn(), PATCH: vi.fn(), DELETE: deleteMock },
  };
});

import { ToastProvider } from "@/components/ui/toast";
import { AddProvider } from "@/features/capture/add-context";
import { PhotosPage } from "@/features/photos";
import type { PlacedPhoto } from "@/features/photos/api";

const BASE = "/api/v1/projects/{project_id}";
const WRITER = ["project.view", "catalog.write", "internal.view", "media.upload"];
const ok = (data: unknown) => ({
  data,
  error: undefined,
  response: { ok: true, status: 200 },
});
const page = (results: unknown[]) => ok({ count: results.length, results });

const kitchenFloor = {
  link: "l-floor",
  room: "kitchen",
  room_name: "Kitchen",
  item: "i1",
  item_name: "Flooring",
  category_kind: "flooring",
  option: "o1",
  option_name: "Oak",
};
const bathTiles = {
  ...kitchenFloor,
  link: "l-tiles",
  room: "bath",
  room_name: "Bathroom",
  item_name: "Tiles",
  category_kind: "tiles",
  option_name: "White tile",
};
const photo = (asset: string, update: object = {}) =>
  ({
    asset,
    label: asset,
    status: "ready",
    created_at: "2026-12-27T10:00:00Z",
    state: "placed",
    taken_for: null,
    draft: null,
    draft_name: "",
    places: [],
    ...update,
  }) as PlacedPhoto;

let photos: PlacedPhoto[];
let drafts: object[];
let capabilities: string[];
const opened = vi.fn();

beforeEach(() => {
  query.current = "";
  drafts = [];
  capabilities = WRITER;
  photos = [
    photo("floor", { places: [kitchenFloor] }),
    photo("bath", { places: [bathTiles] }),
    photo("loose", { state: "unplaced", taken_for: "kitchen" }),
    photo("lost", { state: "unplaced" }),
    photo("both", { state: "several_rooms", places: [kitchenFloor, bathTiles] }),
  ];
  deleteMock.mockResolvedValue(ok(undefined));
  getMock.mockImplementation(async (route: string) => {
    if (route === "/api/v1/projects/{id}/")
      return ok({
        id: "p1",
        currency: "EUR",
        my_membership: { id: "m1", role: "owner", capabilities },
      });
    if (route === `${BASE}/photos/`) return page(photos);
    if (route === `${BASE}/rooms/`)
      return page([
        { id: "kitchen", name: "Kitchen", room_type: "kitchen" },
        { id: "bath", name: "Bathroom", room_type: "bathroom" },
      ]);
    if (route === `${BASE}/options/`) return page(drafts);
    if (route === `${BASE}/sort-photos/`) return ok({ waiting: 0, groups: [] });
    return page([]);
  });
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <AddProvider
          sheet={({ start }) => {
            if (start) opened(start);
            return null;
          }}
        >
          <PhotosPage projectId="p1" />
        </AddProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

it("groups photos by room, with the icon of the type on each", async () => {
  show();
  const kitchen = await screen.findByRole("region", { name: "Kitchen 1" });
  expect(within(kitchen).getByRole("button", { name: "Oak" })).toBeTruthy();
  expect(kitchen.querySelector("[data-kind=flooring]")).toBeTruthy();
  expect(
    screen.getByRole("region", { name: "Bathroom 1" }).querySelector("[data-kind=tiles]"),
  ).toBeTruthy();
});

it("lists photos without a place first, and keeps the room they were taken in", async () => {
  drafts = [{ id: "d1", name: "Old tap", requirement: null }];
  show();
  const loose = await screen.findByRole("region", { name: "Without a place 3" });
  expect(screen.getAllByRole("region")[0]).toBe(loose);
  fireEvent.click(
    within(loose).getByRole("button", { name: "Choose a place for photo 1" }),
  );
  expect(opened).toHaveBeenLastCalledWith({
    roomId: "kitchen",
    photo: { assetId: "loose", draftId: null, draftName: "" },
  });
  // An alternative of an older version, without a photo.
  fireEvent.click(
    within(loose).getByRole("button", { name: "Choose a place for Old tap" }),
  );
  expect(opened).toHaveBeenLastCalledWith({
    photo: { assetId: "", draftId: "d1", draftName: "Old tap" },
  });
});

it("lets a person decide about a photo in two rooms, and changes nothing before that", async () => {
  show();
  const both = await screen.findByRole("region", { name: "In more than one room" });
  expect(both.textContent).toContain(
    "Kitchen, Flooring, Oak; Bathroom, Tiles, White tile",
  );
  expect(deleteMock).not.toHaveBeenCalled();
  fireEvent.click(within(both).getByRole("button", { name: "Only in Kitchen" }));
  await waitFor(() => expect(deleteMock).toHaveBeenCalledTimes(1));
  expect(deleteMock.mock.calls[0][1].params.path).toMatchObject({
    id: "both",
    link_id: "l-tiles",
  });
});

it("can show one room", async () => {
  query.current = "room=kitchen";
  show();
  await screen.findByRole("region", { name: "Kitchen 1" });
  expect(screen.queryByRole("region", { name: /^Bathroom/ })).toBeNull();
  expect(screen.getByRole("region", { name: "Without a place 1" })).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Room"), { target: { value: "bath" } });
  expect(replaceMock.mock.calls[0][0]).toBe("/projects/p1/files?room=bath");
});

it("shows someone from outside only the photos, with nothing to sort", async () => {
  capabilities = ["project.view"];
  photos = photos.slice(0, 1);
  show();
  await screen.findByRole("region", { name: "Kitchen 1" });
  expect(screen.queryByRole("button", { name: /place/ })).toBeNull();
  const asked = getMock.mock.calls.map(([route]) => route);
  expect(asked).not.toContain(`${BASE}/sort-photos/`);
  expect(asked).not.toContain(`${BASE}/options/`);
});
