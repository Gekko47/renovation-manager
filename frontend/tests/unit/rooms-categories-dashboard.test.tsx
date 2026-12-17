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
import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

const { getMock, postMock, patchMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  patchMock: vi.fn(),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: patchMock, DELETE: vi.fn() },
  };
});

import {
  CategoriesManager,
  DashboardSummary,
  RoomDetail,
  RoomsList,
} from "@/features/requirements";

afterEach(() => cleanup());

beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false;
  };
});

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

function err(status: number, message: string) {
  return {
    data: undefined,
    error: {
      error: { code: "error", message, details: {}, request_id: "req-1" },
    },
    response: { ok: false, status },
  };
}

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results };
}

function projectResponse(capabilities: string[]) {
  return ok({
    id: "project-1",
    name: "House",
    status: "active",
    currency: "EUR",
    price_basis: "inclusive",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    my_membership: { id: "m1", role: "owner", capabilities },
  });
}

const activeRoom = {
  id: "room-1",
  project: "project-1",
  name: "Main kitchen",
  room_type: "kitchen",
  level: "1",
  description: "Ground floor kitchen",
  internal_notes: "Fuse box behind cupboard",
  archived_at: null,
  archived_by: null,
};

const archivedRoom = {
  ...activeRoom,
  id: "room-2",
  name: "Old utility",
  room_type: "utility",
  level: "",
  description: "",
  internal_notes: "",
  archived_at: "2026-02-01T00:00:00Z",
  archived_by: "user-1",
};

const categories = {
  active: [
    { id: "cat-1", project: "project-1", name: "Kitchen" },
    { id: "cat-2", project: "project-1", name: "Bathroom" },
  ],
  archived: [{ id: "cat-3", project: "project-1", name: "Old category" }],
};

function mockRoomRoutes(
  opts: {
    capabilities?: string[];
    rooms?: unknown[];
    room?: unknown;
    assets?: unknown[];
  } = {},
) {
  getMock.mockImplementation(
    (
      path: string,
      init?: {
        params?: {
          query?: Record<string, unknown>;
          path?: Record<string, string>;
        };
      },
    ) => {
      const route = String(path ?? "");
      if (route === "/api/v1/projects/{id}/")
        return Promise.resolve(
          projectResponse(
            opts.capabilities ?? [
              "project.view",
              "catalog.write",
              "media.upload",
            ],
          ),
        );
      if (route === "/api/v1/projects/{project_id}/rooms/") {
        return Promise.resolve(
          ok(page(opts.rooms ?? [activeRoom, archivedRoom])),
        );
      }
      if (route === "/api/v1/projects/{project_id}/rooms/{id}/") {
        return Promise.resolve(ok(opts.room ?? activeRoom));
      }
      if (route === "/api/v1/projects/{project_id}/requirements/") {
        return Promise.resolve(
          ok(
            page([
              {
                id: "item-1",
                project: "project-1",
                room: "room-1",
                name: "Kitchen flooring",
                status: "researching",
                priority: "high",
                quantity: "12",
                unit: "m2",
              },
            ]),
          ),
        );
      }
      if (route === "/api/v1/projects/{project_id}/assets/") {
        return Promise.resolve(ok(page(opts.assets ?? [])));
      }
      if (route === "/api/v1/projects/{project_id}/categories/") {
        const archived = Boolean(init?.params?.query?.archived);
        return Promise.resolve(
          ok(page(archived ? categories.archived : categories.active)),
        );
      }
      return Promise.resolve(ok(page([])));
    },
  );
}

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset();
  patchMock.mockReset();
});

describe("RoomsList", () => {
  it("lists rooms, creates one with trimmed fields, and archives through confirmation", async () => {
    mockRoomRoutes();
    postMock.mockImplementation((path: string) => {
      if (path.includes("/archive/"))
        return Promise.resolve(
          ok({ ...activeRoom, archived_at: "2026-03-01T00:00:00Z" }),
        );
      return Promise.resolve(ok({ ...activeRoom, id: "room-9" }));
    });

    render(<RoomsList projectId="project-1" />, { wrapper });
    expect(
      await screen.findByRole("link", { name: "Main kitchen" }),
    ).toBeTruthy();
    expect(screen.getByText("Ground floor kitchen")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Create a room" }));
    fireEvent.change(screen.getByLabelText("Room name"), {
      target: { value: "  Dining room  " },
    });
    fireEvent.change(screen.getByLabelText("Room type"), {
      target: { value: "dining_room" },
    });
    fireEvent.change(screen.getByLabelText("Level (optional)"), {
      target: { value: "  2  " },
    });
    fireEvent.change(screen.getByLabelText("Description (optional)"), {
      target: { value: "  Next to kitchen  " },
    });
    fireEvent.change(screen.getByLabelText("Internal notes (optional)"), {
      target: { value: "  Door sticks  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create room" }));

    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/rooms/",
    );
    expect(postMock.mock.calls[0]?.[1]?.body).toEqual({
      name: "Dining room",
      room_type: "dining_room",
      level: "2",
      description: "Next to kitchen",
      internal_notes: "Door sticks",
    });

    const roomCard = screen
      .getByRole("link", { name: "Main kitchen" })
      .closest("li") as HTMLElement;
    fireEvent.click(
      within(roomCard).getByRole("button", { name: "Archive room" }),
    );
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Archive room" }),
    );
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(2));
    expect(postMock.mock.calls[1]?.[0]).toBe(
      "/api/v1/projects/{project_id}/rooms/{id}/archive/",
    );
  });

  it("shows validation, empty/read-only, error and archive failure states", async () => {
    mockRoomRoutes({ rooms: [], capabilities: ["project.view"] });
    const { unmount } = render(<RoomsList projectId="project-1" />, {
      wrapper,
    });
    expect(
      await screen.findByText("No rooms yet. Create a room to start planning."),
    ).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Create a room" })).toBeNull();
    unmount();

    mockRoomRoutes();
    const writer = render(<RoomsList projectId="project-1" />, { wrapper });
    fireEvent.click(
      await screen.findByRole("button", { name: "Create a room" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Create room" }));
    expect(await screen.findByText("Enter a room name.")).toBeTruthy();
    postMock.mockResolvedValueOnce(err(400, "Room name already used."));
    fireEvent.change(screen.getByLabelText("Room name"), {
      target: { value: "Kitchen" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create room" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Room name already used.",
    );
    writer.unmount();

    mockRoomRoutes();
    postMock.mockResolvedValueOnce(err(409, "Cannot archive room."));
    render(<RoomsList projectId="project-1" />, { wrapper });
    const card = (
      await screen.findByRole("link", { name: "Main kitchen" })
    ).closest("li") as HTMLElement;
    fireEvent.click(within(card).getByRole("button", { name: "Archive room" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Archive room" }),
    );
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Cannot archive room.",
    );
  });

  it("surfaces room load errors", async () => {
    getMock.mockImplementation((path: string) => {
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(projectResponse(["project.view"]));
      if (path === "/api/v1/projects/{project_id}/rooms/")
        return Promise.resolve(err(500, "Rooms unavailable"));
      return Promise.resolve(ok(page([])));
    });
    render(<RoomsList projectId="project-1" />, { wrapper });
    expect(await screen.findByText("Rooms unavailable")).toBeTruthy();
  });
});

describe("RoomDetail", () => {
  it("renders details, photos section and an editable form, and saves edits", async () => {
    mockRoomRoutes();
    patchMock.mockResolvedValue(ok(activeRoom));

    render(<RoomDetail projectId="project-1" roomId="room-1" />, { wrapper });
    expect(
      await screen.findByRole("heading", { name: "Main kitchen" }),
    ).toBeTruthy();
    expect(screen.getByText("Ground floor kitchen")).toBeTruthy();
    expect(screen.getByText("Fuse box behind cupboard")).toBeTruthy();
    expect(
      await screen.findByRole("link", { name: "Kitchen flooring" }),
    ).toBeTruthy();
    expect(screen.getByText(/researching/)).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Add renovation item" }),
    ).toBeTruthy();
    expect(
      screen.getByRole("heading", { name: "Photos and files" }),
    ).toBeTruthy();
    expect(screen.getByText("No files linked to this room yet.")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Upload a file" })).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Room name"), {
      target: { value: "Renamed kitchen" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save room" }));
    await waitFor(() => expect(patchMock).toHaveBeenCalledTimes(1));
    expect(patchMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/rooms/{id}/",
    );
    expect(patchMock.mock.calls[0]?.[1]?.body).toMatchObject({
      name: "Renamed kitchen",
      room_type: "kitchen",
    });
  });

  it("archives and restores with confirmations and handles API errors", async () => {
    mockRoomRoutes();
    postMock.mockResolvedValue(ok(activeRoom));
    const { unmount } = render(
      <RoomDetail projectId="project-1" roomId="room-1" />,
      { wrapper },
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Archive room" }),
    );
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Archive room" }),
    );
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/rooms/{id}/archive/",
    );
    unmount();

    mockRoomRoutes({ room: archivedRoom });
    postMock.mockResolvedValueOnce(err(409, "Could not restore."));
    render(<RoomDetail projectId="project-1" roomId="room-2" />, { wrapper });
    expect(
      await screen.findByRole("heading", { name: "Old utility" }),
    ).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Edit room" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Upload a file" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Restore room" }));
    const restoreDialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(restoreDialog).getByRole("button", { name: "Restore room" }),
    );
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Could not restore.",
    );
  });

  it("hides write controls without capabilities and handles missing/error room states", async () => {
    mockRoomRoutes({ capabilities: ["project.view"] });
    const { unmount } = render(
      <RoomDetail projectId="project-1" roomId="room-1" />,
      { wrapper },
    );
    expect(
      await screen.findByRole("heading", { name: "Main kitchen" }),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Archive room" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Edit room" })).toBeNull();
    unmount();

    getMock.mockImplementation((path: string) => {
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(projectResponse(["project.view"]));
      if (path === "/api/v1/projects/{project_id}/rooms/{id}/")
        return Promise.resolve(ok(null));
      return Promise.resolve(ok(page([])));
    });
    render(<RoomDetail projectId="project-1" roomId="room-1" />, { wrapper });
    expect(await screen.findByText("Room not found.")).toBeTruthy();
  });

  it("renders room load errors", async () => {
    getMock.mockImplementation((path: string) => {
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(projectResponse(["project.view"]));
      if (path === "/api/v1/projects/{project_id}/rooms/{id}/")
        return Promise.resolve(err(404, "Room missing"));
      return Promise.resolve(ok(page([])));
    });
    render(<RoomDetail projectId="project-1" roomId="room-1" />, { wrapper });
    expect(await screen.findByText("Room missing")).toBeTruthy();
  });
});

describe("CategoriesManager", () => {
  it("lists active and archived categories and supports create, archive and restore", async () => {
    mockRoomRoutes({ capabilities: ["project.view", "catalog.write"] });
    postMock.mockImplementation((path: string) => {
      if (path.includes("/archive/"))
        return Promise.resolve(ok(categories.active[0]));
      if (path.includes("/restore/"))
        return Promise.resolve(ok(categories.archived[0]));
      return Promise.resolve(
        ok({ id: "cat-9", project: "project-1", name: "Garden" }),
      );
    });

    render(<CategoriesManager projectId="project-1" />, { wrapper });
    expect(await screen.findByText("Kitchen")).toBeTruthy();
    expect(screen.getByText("Bathroom")).toBeTruthy();
    expect(screen.getByText("Archived categories")).toBeTruthy();
    expect(screen.getByText("Old category")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("New category name"), {
      target: { value: "  Garden  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create category" }));
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/categories/",
    );
    expect(postMock.mock.calls[0]?.[1]?.body).toEqual({ name: "Garden" });

    const kitchenRow = screen.getByText("Kitchen").closest("li") as HTMLElement;
    fireEvent.click(
      within(kitchenRow).getByRole("button", { name: "Archive" }),
    );
    const archiveDialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(archiveDialog).getByRole("button", { name: "Archive category" }),
    );
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(2));
    expect(postMock.mock.calls[1]?.[0]).toBe(
      "/api/v1/projects/{project_id}/categories/{id}/archive/",
    );

    const archivedRow = screen
      .getByText("Old category")
      .closest("li") as HTMLElement;
    fireEvent.click(
      within(archivedRow).getByRole("button", { name: "Restore" }),
    );
    const restoreDialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(restoreDialog).getByRole("button", { name: "Restore category" }),
    );
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(3));
    expect(postMock.mock.calls[2]?.[0]).toBe(
      "/api/v1/projects/{project_id}/categories/{id}/restore/",
    );
  });

  it("shows validation/form errors and action errors", async () => {
    mockRoomRoutes({ capabilities: ["project.view", "catalog.write"] });
    render(<CategoriesManager projectId="project-1" />, { wrapper });
    fireEvent.click(
      await screen.findByRole("button", { name: "Create category" }),
    );
    expect(await screen.findByText("Enter a category name.")).toBeTruthy();

    postMock.mockResolvedValueOnce(err(400, "Category exists."));
    fireEvent.change(screen.getByLabelText("New category name"), {
      target: { value: "Kitchen" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create category" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Category exists.",
    );

    postMock.mockResolvedValueOnce(err(409, "Cannot archive category."));
    const kitchenRow = screen.getByText("Kitchen").closest("li") as HTMLElement;
    fireEvent.click(
      within(kitchenRow).getByRole("button", { name: "Archive" }),
    );
    const archiveDialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(archiveDialog).getByRole("button", { name: "Archive category" }),
    );
    await waitFor(() =>
      expect(
        screen
          .getAllByRole("alert")
          .some((a) => a.textContent?.includes("Cannot archive category.")),
      ).toBe(true),
    );

    postMock.mockResolvedValueOnce(err(409, "Cannot restore category."));
    const archivedRow = screen
      .getByText("Old category")
      .closest("li") as HTMLElement;
    fireEvent.click(
      within(archivedRow).getByRole("button", { name: "Restore" }),
    );
    const restoreDialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(restoreDialog).getByRole("button", { name: "Restore category" }),
    );
    await waitFor(() =>
      expect(
        screen
          .getAllByRole("alert")
          .some((a) => a.textContent?.includes("Cannot restore category.")),
      ).toBe(true),
    );
  });

  it("hides write controls for read-only members and renders empty/error states", async () => {
    getMock.mockImplementation(
      (
        path: string,
        init?: { params?: { query?: Record<string, unknown> } },
      ) => {
        const route = String(path ?? "");
        if (route === "/api/v1/projects/{id}/")
          return Promise.resolve(projectResponse(["project.view"]));
        if (route === "/api/v1/projects/{project_id}/categories/") {
          return Promise.resolve(
            ok(
              page(
                init?.params?.query?.archived
                  ? []
                  : [{ id: "cat-1", name: "Kitchen" }],
              ),
            ),
          );
        }
        return Promise.resolve(ok(page([])));
      },
    );
    const { unmount } = render(<CategoriesManager projectId="project-1" />, {
      wrapper,
    });
    expect(await screen.findByText("Kitchen")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Archive" })).toBeNull();
    expect(screen.queryByLabelText("New category name")).toBeNull();
    unmount();

    getMock.mockImplementation((path: string) => {
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(
          projectResponse(["project.view", "catalog.write"]),
        );
      if (path === "/api/v1/projects/{project_id}/categories/")
        return Promise.resolve(ok(page([])));
      return Promise.resolve(ok(page([])));
    });
    render(<CategoriesManager projectId="project-1" />, { wrapper });
    expect(await screen.findByText("No categories yet.")).toBeTruthy();
  });

  it("renders category load errors", async () => {
    getMock.mockImplementation((path: string) => {
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(projectResponse(["project.view"]));
      if (path === "/api/v1/projects/{project_id}/categories/")
        return Promise.resolve(err(500, "Categories unavailable"));
      return Promise.resolve(ok(page([])));
    });
    render(<CategoriesManager projectId="project-1" />, { wrapper });
    expect(await screen.findByText("Categories unavailable")).toBeTruthy();
  });
});

describe("DashboardSummary", () => {
  it("renders status/room counts, recent activity, and no budget block without budget.view", async () => {
    getMock.mockImplementation((path: string) => {
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(projectResponse(["project.view"]));
      if (path === "/api/v1/projects/{project_id}/dashboard/") {
        return Promise.resolve(
          ok({
            by_status: { approved: 2, to_research: 1 },
            by_room: [
              { room_id: "room-1", room_name: "Kitchen", count: 2 },
              { room_id: null, room_name: null, count: 1 },
            ],
            recent_audit_events: [
              {
                id: "ev-1",
                event_type: "project.updated",
                created_at: "2026-01-02T00:00:00Z",
              },
              { event_type: "fallback-event" },
            ],
          }),
        );
      }
      return Promise.resolve(ok(page([])));
    });

    render(<DashboardSummary projectId="project-1" />, { wrapper });
    expect(
      await screen.findByRole("heading", { name: "Dashboard" }),
    ).toBeTruthy();
    expect(screen.getByText("Kitchen")).toBeTruthy();
    expect(screen.getAllByText("No room").length).toBeGreaterThan(0);
    expect(screen.getByText(/project\.updated/)).toBeTruthy();
    expect(screen.getByText(/2026-01-02T00:00:00Z/)).toBeTruthy();
    expect(screen.getByText("fallback-event")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Budget" })).toBeNull();
    // Requirements by status renders every canonical status row with zero fallback.
    expect(screen.getByText("to research")).toBeTruthy();
    expect(screen.getByText("on hold")).toBeTruthy();
  });

  it("shows the budget block when permitted and handles empty/error/absent data", async () => {
    getMock.mockImplementation((path: string) => {
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(
          projectResponse(["project.view", "budget.view"]),
        );
      if (path === "/api/v1/projects/{project_id}/budget/") {
        return Promise.resolve(
          ok({
            currency: "EUR",
            price_basis: "inclusive",
            unpriced_requirements: 0,
            foreign_currency_prices: 0,
            project: {
              planned: "1000.00",
              forecast: "900.00",
              remaining: "100.00",
              unallocated: "0.00",
              contingency_amount: "0.00",
            },
          }),
        );
      }
      if (path === "/api/v1/projects/{project_id}/dashboard/") {
        return Promise.resolve(
          ok({ by_status: {}, by_room: [], recent_audit_events: [] }),
        );
      }
      return Promise.resolve(ok(page([])));
    });
    const { unmount } = render(<DashboardSummary projectId="project-1" />, {
      wrapper,
    });
    expect(
      await screen.findByRole("heading", { name: "Dashboard" }),
    ).toBeTruthy();
    expect(screen.getByText("No requirements yet.")).toBeTruthy();
    expect(screen.getByText("No recent activity.")).toBeTruthy();
    expect(await screen.findByRole("heading", { name: "Budget" })).toBeTruthy();
    expect(screen.getByText(/EUR, inc\. tax/)).toBeTruthy();
    unmount();

    getMock.mockImplementation((path: string) => {
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(projectResponse(["project.view"]));
      if (path === "/api/v1/projects/{project_id}/dashboard/")
        return Promise.resolve(err(500, "Dashboard down"));
      return Promise.resolve(ok(page([])));
    });
    const errored = render(<DashboardSummary projectId="project-1" />, {
      wrapper,
    });
    expect(await screen.findByText("Dashboard down")).toBeTruthy();
    errored.unmount();

    getMock.mockImplementation((path: string) => {
      if (path === "/api/v1/projects/{id}/")
        return Promise.resolve(projectResponse(["project.view"]));
      if (path === "/api/v1/projects/{project_id}/dashboard/")
        return Promise.resolve(ok(null));
      return Promise.resolve(ok(page([])));
    });
    render(<DashboardSummary projectId="project-1" />, { wrapper });
    expect(
      await screen.findByText("Could not load the dashboard."),
    ).toBeTruthy();
  });
});
