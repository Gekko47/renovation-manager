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

const categories = {
  active: [
    { id: "cat-1", project: "project-1", name: "Kitchen" },
    { id: "cat-2", project: "project-1", name: "Bathroom" },
  ],
  archived: [{ id: "cat-3", project: "project-1", name: "Old category" }],
};

function mockCategoryRoutes(capabilities: string[]) {
  getMock.mockImplementation(
    (
      path: string,
      init?: { params?: { query?: Record<string, unknown> } },
    ) => {
      const route = String(path ?? "");
      if (route === "/api/v1/projects/{id}/")
        return Promise.resolve(projectResponse(capabilities));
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

describe("CategoriesManager", () => {
  it("lists active and archived categories and supports create, archive and restore", async () => {
    mockCategoryRoutes(["project.view", "catalog.write"]);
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
    mockCategoryRoutes(["project.view", "catalog.write"]);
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
