import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";

const { getMock, postMock, patchMock, pushMock, replaceMock, query } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  patchMock: vi.fn(),
  pushMock: vi.fn(),
  replaceMock: vi.fn(),
  query: { current: "" },
}));

const router = { push: pushMock, replace: replaceMock };
vi.mock("next/navigation", () => ({
  usePathname: () => "/projects/p1/rooms",
  useRouter: () => router,
  useSearchParams: () => new URLSearchParams(query.current),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: patchMock, DELETE: vi.fn() },
  };
});

import { ToastProvider } from "@/components/ui/toast";
import { AddProvider } from "@/features/capture/add-context";
import { ItemsList, RoomsHome, RoomWorkspace } from "@/features/requirements";

const ROOMS = "/api/v1/projects/{project_id}/rooms/";
const WRITER = ["project.view", "catalog.write", "internal.view", "prices.view"];

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}
function fail(status: number, message: string) {
  return {
    data: undefined,
    error: { error: { code: "error", message, details: {}, request_id: "r" } },
    response: { ok: false, status },
  };
}
function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results };
}

const kitchen = {
  id: "kitchen",
  name: "Kitchen",
  room_type: "kitchen",
  sort_order: 0,
  description: "Ground floor",
  internal_notes: "",
  level: "",
  archived_at: null as string | null,
};
const bathroom = { ...kitchen, id: "bathroom", name: "Bathroom", description: "" };

function item(name: string, group: string, extra: object = {}) {
  return {
    id: name.toLowerCase().replaceAll(" ", "-"),
    name,
    room: "kitchen",
    room_name: "Kitchen",
    category: "cat-1",
    category_name: "Walls",
    category_kind: "tiles",
    quantity: "12.000",
    unit: "square_metre",
    status: "shortlisted",
    group,
    alternatives: 3,
    chosen: [],
    cover_asset_id: null,
    ...extra,
  };
}

const kitchenItems = [
  item("Wall tiles", "needs_decision"),
  item("Worktop", "to_buy", {
    status: "approved",
    cover_asset_id: "asset-1",
    chosen: [
      {
        id: "opt-1",
        name: "Oak 40mm",
        supplier_id: "s1",
        supplier_name: "Tile Depot",
        converted_unit_price: "42.0000",
        unpriced: false,
      },
    ],
  }),
];

function mockApi({
  capabilities = WRITER,
  rooms = [kitchen, bathroom],
  room = kitchen,
  items = kitchenItems,
  loose = [] as object[],
  roomsResponse,
  photos = {},
}: {
  capabilities?: string[];
  rooms?: object[];
  room?: object;
  items?: object[];
  loose?: object[];
  roomsResponse?: unknown;
  photos?: object;
} = {}) {
  getMock.mockImplementation(
    (path: string, init?: { params?: { query?: Record<string, unknown> } }) => {
      const params = init?.params?.query ?? {};
      if (path === "/api/v1/auth/me/") return Promise.resolve(ok({ id: "u1" }));
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(
          ok({
            id: "p1",
            name: "House",
            currency: "EUR",
            my_membership: { id: "m1", role: "owner", capabilities },
          }),
        );
      if (path === ROOMS)
        return Promise.resolve(roomsResponse ?? ok(page(params.archived ? [] : rooms)));
      if (path === `${ROOMS}{id}/`) return Promise.resolve(ok(room));
      if (path === "/api/v1/projects/{project_id}/room-items/")
        return Promise.resolve(ok(page(params.unassigned ? loose : items)));
      if (path === "/api/v1/projects/{project_id}/dashboard/")
        return Promise.resolve(
          ok({
            by_status: {},
            by_room: [
              {
                room_id: "kitchen",
                room_name: "Kitchen",
                count: 2,
                total: 2,
                decided: 1,
                needs_decision: 1,
              },
              {
                room_id: null,
                room_name: "",
                count: loose.length,
                total: loose.length,
                decided: 0,
                needs_decision: 0,
              },
            ],
          }),
        );
      if (path === "/api/v1/projects/{project_id}/categories/")
        return Promise.resolve(ok(page([{ id: "cat-1", name: "Walls" }])));
      if (path === "/api/v1/projects/{project_id}/photos/summary/")
        return Promise.resolve(
          ok({ unplaced: 0, several_rooms: 0, rooms: [], ...photos }),
        );
      return Promise.resolve(ok(page([])));
    },
  );
}

const opened = vi.fn();

function show(ui: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <AddProvider
          sheet={({ start }) => {
            if (start) opened(start);
            return null;
          }}
        >
          {ui}
        </AddProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

async function openMenu(name: string | RegExp) {
  fireEvent.keyDown(await screen.findByRole("button", { name }), {
    key: "Enter",
  });
}

beforeAll(() => {
  window.ResizeObserver ??= class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  Element.prototype.scrollIntoView ??= () => undefined;
  Element.prototype.hasPointerCapture ??= () => false;
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
});

beforeEach(() => {
  for (const mock of [getMock, postMock, patchMock, pushMock, replaceMock, opened])
    mock.mockReset();
  query.current = "";
  window.localStorage.clear();
});
afterEach(() => cleanup());

it("opens the first room, then the last-used one", async () => {
  mockApi();
  const first = show(<RoomsHome projectId="p1" />);
  await waitFor(() =>
    expect(replaceMock).toHaveBeenLastCalledWith("/projects/p1/rooms/kitchen"),
  );
  first.unmount();

  mockApi({ room: bathroom });
  const visit = show(<RoomWorkspace projectId="p1" roomId="bathroom" />);
  await screen.findByRole("heading", { level: 1, name: "Bathroom" });
  visit.unmount();

  show(<RoomsHome projectId="p1" />);
  await waitFor(() =>
    expect(replaceMock).toHaveBeenLastCalledWith("/projects/p1/rooms/bathroom"),
  );
});

it("ignores a last-used room that no longer exists", async () => {
  window.localStorage.setItem("rm:ui:u1:p1", JSON.stringify({ lastRoomId: "gone" }));
  mockApi();
  show(<RoomsHome projectId="p1" />);
  await waitFor(() =>
    expect(replaceMock).toHaveBeenLastCalledWith("/projects/p1/rooms/kitchen"),
  );
});

it("shows every item in the room as a picture, first what still has to be chosen", async () => {
  mockApi();
  show(<RoomWorkspace projectId="p1" roomId="kitchen" />);

  const open = await screen.findByRole("region", { name: "To choose 1" });
  const tile = within(open).getAllByRole("listitem")[0];
  expect(tile.textContent).toContain("3 alternatives");
  // Without a photo the icon of the type stands in.
  expect(tile.querySelector("[data-kind=tiles]")).toBeTruthy();
  expect(
    within(tile).getByRole("link", { name: "Wall tiles" }).getAttribute("href"),
  ).toBe("/projects/p1/requirements/wall-tiles");

  const chosen = screen.getByRole("region", { name: "Chosen 1" });
  expect(chosen.textContent).toContain("Oak 40mm, 42.00 EUR / m²");
  expect(chosen.querySelector("img")?.getAttribute("src")).toContain("asset-1");
  expect(chosen.querySelector("[data-kind=tiles]")).toBeTruthy();

  const nav = screen.getByRole("navigation", { name: "Choose a room" });
  const current = await within(nav).findByRole("link", {
    name: /Kitchen.*1 of 2 chosen/,
  });
  expect(current.getAttribute("aria-current")).toBe("page");
  expect(
    within(nav)
      .getByRole("link", { name: /^Bathroom/ })
      .getAttribute("href"),
  ).toBe("/projects/p1/rooms/bathroom");
  expect(within(nav).queryByRole("link", { name: /No room/ })).toBeNull();
});

it("adds to the open room", async () => {
  mockApi({ items: [] });
  show(<RoomWorkspace projectId="p1" roomId="kitchen" />);
  fireEvent.click(await screen.findByRole("button", { name: "Add to Kitchen" }));
  expect(opened).toHaveBeenCalledWith({ roomId: "kitchen" });
});

it("says how many photos of this room have no place, and leads to them", async () => {
  mockApi({ photos: { rooms: [{ room: "kitchen", placed: 0, unplaced: 2 }] } });
  show(<RoomWorkspace projectId="p1" roomId="kitchen" />);
  const link = await screen.findByRole("link", { name: "2 photos without a place" });
  expect(link.getAttribute("href")).toBe("/projects/p1/files?room=kitchen");
});

it("adds a room with only its type", async () => {
  mockApi();
  postMock.mockResolvedValue(ok({ ...bathroom, id: "bathroom-2" }));
  show(<RoomWorkspace projectId="p1" roomId="kitchen" />);
  fireEvent.click(await screen.findByRole("button", { name: "Add room" }));
  const sheet = within(await screen.findByRole("dialog", { name: "Add room" }));
  fireEvent.click(sheet.getByRole("button", { name: "Add room" }));
  expect(await sheet.findByText("Choose a room type.")).toBeTruthy();
  fireEvent.change(sheet.getByLabelText("Room type"), { target: { value: "bathroom" } });
  fireEvent.click(sheet.getByRole("button", { name: "Add room" }));
  await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
  // There is a Bathroom already.
  expect(postMock.mock.calls[0][1].body).toMatchObject({
    name: "Bathroom 2",
    room_type: "bathroom",
  });
});

it("groups all items by room, type or status, and filters them", async () => {
  const items = [
    ...kitchenItems,
    item("Basin", "other", {
      room: "bathroom",
      room_name: "Bathroom",
      category: "cat-2",
      category_name: "Basin",
      category_kind: "basin",
    }),
    item("Old lamp", "other", { status: "cancelled" }),
  ];
  mockApi({ items });
  const headings = () =>
    screen.getAllByRole("heading", { level: 2 }).map((entry) => entry.textContent);
  const byRoom = show(<ItemsList projectId="p1" />);
  await screen.findByRole("link", { name: "Basin" });
  expect(headings()).toEqual(["Kitchen 2", "Bathroom 1"]);
  expect(screen.queryByText("Old lamp")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "By type" }));
  expect(replaceMock.mock.calls[0][0]).toBe("/projects/p1/requirements?group=type");
  byRoom.unmount();

  query.current = "group=type";
  const byType = show(<ItemsList projectId="p1" />);
  await screen.findByRole("link", { name: "Basin" });
  expect(headings()).toEqual(["Basin 1", "Walls 2"]);
  byType.unmount();

  query.current = "group=status";
  const byStatus = show(<ItemsList projectId="p1" />);
  await screen.findByRole("link", { name: "Basin" });
  expect(headings()).toEqual([
    "Ready to choose 1",
    "Still looking 1",
    "To buy 1",
    "Cancelled 1",
  ]);
  byStatus.unmount();

  query.current = "room=bathroom";
  show(<ItemsList projectId="p1" />);
  await screen.findByRole("link", { name: "Basin" });
  expect(headings()).toEqual(["Bathroom 1"]);
  // Only types of this room, so that no choice ends in an empty list.
  expect(
    [...(screen.getByLabelText("Type") as HTMLSelectElement).options].map((o) => o.text),
  ).toEqual(["Any type", "Basin"]);
});

it("keeps the form and shows the server message when saving fails", async () => {
  mockApi();
  patchMock.mockResolvedValue(fail(400, "Room name already used."));
  show(<RoomWorkspace projectId="p1" roomId="kitchen" />);
  await openMenu("Room options");
  fireEvent.click(await screen.findByRole("menuitem", { name: "Edit room" }));
  const sheet = await screen.findByRole("dialog", { name: "Edit room" });
  const name = within(sheet).getByLabelText("Name (optional)") as HTMLInputElement;
  fireEvent.change(name, { target: { value: "Bathroom" } });
  fireEvent.click(within(sheet).getByRole("button", { name: "Save room" }));
  expect((await within(sheet).findByRole("alert")).textContent).toBe(
    "Room name already used.",
  );
  expect(name.value).toBe("Bathroom");
});

it("archives after confirmation and restores an archived room", async () => {
  mockApi();
  postMock.mockResolvedValueOnce(fail(409, "Cannot archive room."));
  const active = show(<RoomWorkspace projectId="p1" roomId="kitchen" />);
  await openMenu("Room options");
  fireEvent.click(await screen.findByRole("menuitem", { name: "Archive room" }));
  fireEvent.click(await screen.findByRole("button", { name: "Archive room" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Cannot archive room.");
  active.unmount();

  mockApi({ room: { ...kitchen, archived_at: "2026-01-01T00:00:00Z" } });
  postMock.mockResolvedValue(ok(kitchen));
  show(<RoomWorkspace projectId="p1" roomId="kitchen" />);
  fireEvent.click(await screen.findByRole("button", { name: "Restore room" }));
  await waitFor(() =>
    expect(postMock).toHaveBeenLastCalledWith(`${ROOMS}{id}/restore/`, expect.anything()),
  );
  expect(screen.queryByRole("button", { name: /^Add to/ })).toBeNull();
});

it("reorders rooms by numbering only the ones that moved", async () => {
  mockApi({ rooms: [kitchen, bathroom, { ...kitchen, id: "hall", name: "Hall" }] });
  patchMock.mockResolvedValue(ok(kitchen));
  show(<RoomWorkspace projectId="p1" roomId="kitchen" />);
  await openMenu("Room options");
  fireEvent.click(await screen.findByRole("menuitem", { name: "Manage rooms" }));
  fireEvent.click(await screen.findByRole("button", { name: "Move Bathroom up" }));
  await waitFor(() => expect(patchMock).toHaveBeenCalledTimes(2));
  expect(
    patchMock.mock.calls.map(([, init]) => [init.params.path.id, init.body.sort_order]),
  ).toEqual([
    ["kitchen", 1],
    ["hall", 2],
  ]);
});

it("assigns a room to an item that has none", async () => {
  query.current = "unassigned=1";
  mockApi({ loose: [item("Door handles", "other", { room: null })] });
  patchMock.mockResolvedValue(ok({}));
  show(<RoomsHome projectId="p1" />);
  await openMenu("Choose a room for Door handles");
  fireEvent.click(await screen.findByRole("menuitem", { name: "Bathroom" }));
  await waitFor(() => expect(patchMock).toHaveBeenCalledTimes(1));
  expect(patchMock.mock.calls[0][1].params.path.id).toBe("door-handles");
  expect(patchMock.mock.calls[0][1].body).toEqual({ room: "bathroom" });
  expect(replaceMock).not.toHaveBeenCalled();
});

it("starts a project from room chips and does not repeat created rooms on retry", async () => {
  mockApi({ rooms: [] });
  postMock
    .mockResolvedValueOnce(ok(kitchen))
    .mockResolvedValueOnce(fail(500, "Try again."));
  show(<RoomsHome projectId="p1" />);
  fireEvent.click(await screen.findByRole("checkbox", { name: "Kitchen" }));
  fireEvent.click(screen.getByRole("checkbox", { name: "Bathroom" }));
  fireEvent.click(screen.getByRole("button", { name: "Add 2 rooms" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Try again.");

  // The page must not leave for the first room while others are outstanding.
  expect(replaceMock).not.toHaveBeenCalled();

  postMock.mockResolvedValueOnce(ok(bathroom));
  mockApi({ rooms: [bathroom, kitchen] });
  fireEvent.click(screen.getByRole("button", { name: "Add selected room" }));
  await waitFor(() =>
    expect(replaceMock).toHaveBeenCalledWith("/projects/p1/rooms/bathroom"),
  );
  expect(postMock.mock.calls.map(([, init]) => init.body.room_type)).toEqual([
    "kitchen",
    "bathroom",
    "bathroom",
  ]);
});

it("is read-only without catalog.write and hides prices it was not given", async () => {
  mockApi({
    capabilities: ["project.view"],
    items: [
      item("Worktop", "to_buy", {
        chosen: [
          {
            id: "opt-1",
            name: "Oak 40mm",
            supplier_id: null,
            supplier_name: null,
            converted_unit_price: null,
            unpriced: false,
          },
        ],
      }),
    ],
  });
  show(<RoomWorkspace projectId="p1" roomId="kitchen" />);
  const list = await screen.findByRole("region", { name: "Chosen 1" });
  expect(list.textContent).toContain("Oak 40mm");
  expect(list.textContent).not.toContain("EUR");
  expect(list.textContent).not.toMatch(/no price yet/i);
  for (const name of [/^Add/, "Room options"])
    expect(screen.queryByRole("button", { name })).toBeNull();
});

it("reports load errors", async () => {
  mockApi({ roomsResponse: fail(500, "Rooms unavailable") });
  show(<RoomsHome projectId="p1" />);
  expect((await screen.findByRole("alert")).textContent).toContain("Rooms unavailable");
});
