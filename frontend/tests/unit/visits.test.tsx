import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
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

const { getMock, postMock, patchMock, routerPush } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  patchMock: vi.fn(),
  routerPush: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: routerPush, replace: vi.fn() }),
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
import { StoresHome, VisitSession } from "@/features/visits";
import { finishVisitSchema, visitActionSchema, visitSchema } from "@/features/visits/schemas";

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
});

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
    defaultOptions: { queries: { retry: false } },
  });
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>{children}</ToastProvider>
    </QueryClientProvider>
  );
}

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

const baseVisit = {
  id: "visit-1",
  project: "project-1",
  supplier: "supplier-1",
  supplier_name: "Acme Supplies",
  branch: "branch-1",
  branch_name: "Acme Dublin",
  visited_on: "2026-01-15",
  visited_by: "user-1",
  internal_notes: "Discussed timber prices",
  requirements: ["req-1"],
  options: ["option-1"],
  archived_at: null,
  archived_by: null,
  created_at: "2026-01-15T00:00:00Z",
  updated_at: "2026-01-15T00:00:00Z",
};

const baseAction = {
  id: "action-1",
  project: "project-1",
  visit: "visit-1",
  description: "Send revised quote",
  due_on: "2026-02-01",
  completed_at: null,
  created_at: "2026-01-15T00:00:00Z",
  updated_at: "2026-01-15T00:00:00Z",
};

let currentAction: Record<string, unknown>;

function mockApi(capabilities: string[]) {
  currentAction = { ...baseAction };
  getMock.mockImplementation((path: string) => {
    const route = String(path ?? "");
    if (route === "/api/v1/projects/{id}/") {
      return Promise.resolve(
        ok({
          id: "project-1",
          name: "House",
          status: "active",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
          my_membership: { id: "m1", role: "owner", capabilities },
        }),
      );
    }
    if (route === "/api/v1/auth/me/") return Promise.resolve(ok({ id: "user-1" }));
    if (route.endsWith("/actions/")) {
      return Promise.resolve(
        ok({ count: 1, next: null, previous: null, results: [currentAction] }),
      );
    }
    if (route.includes("/actions/")) {
      return Promise.resolve(ok(currentAction));
    }
    if (route === "/api/v1/projects/{project_id}/visits/{id}/") {
      return Promise.resolve(ok(baseVisit));
    }
    if (route === "/api/v1/projects/{project_id}/visits/") {
      return Promise.resolve(
        ok({ count: 1, next: null, previous: null, results: [baseVisit] }),
      );
    }
    if (route === "/api/v1/projects/{project_id}/rooms/") {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [{ id: "room-1", project: "project-1", name: "Kitchen" }],
        }),
      );
    }
    if (route === "/api/v1/projects/{project_id}/categories/") {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [
            { id: "category-1", project: "project-1", name: "Flooring" },
          ],
        }),
      );
    }
    if (route.includes("/suppliers/") && route.includes("/branches")) {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [
            {
              id: "branch-1",
              project: "project-1",
              supplier: "supplier-1",
              name: "Acme Dublin",
            },
          ],
        }),
      );
    }
    if (route.includes("/suppliers")) {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [
            {
              id: "supplier-1",
              project: "project-1",
              name: "Acme Supplies",
              supplier_type: "retailer",
            },
          ],
        }),
      );
    }
    if (route.includes("/requirements")) {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [
            {
              id: "req-1",
              project: "project-1",
              name: "Kitchen flooring",
              room: "room-1",
              category: "category-1",
              status: "researching",
            },
            {
              id: "req-2",
              project: "project-1",
              name: "Loose lamp",
              room: null,
              category: "category-1",
              status: "researching",
            },
          ],
        }),
      );
    }
    if (route.includes("/options")) {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [
            {
              id: "option-1",
              project: "project-1",
              name: "Oak option",
              requirement: "req-1",
            },
          ],
        }),
      );
    }
    if (route.includes("/assets/")) {
      return Promise.resolve(
        ok({ count: 0, next: null, previous: null, results: [] }),
      );
    }
    return Promise.resolve(ok({}));
  });
  postMock.mockImplementation((path: string) => {
    const route = String(path ?? "");
    if (route.includes("/complete/")) {
      currentAction = {
        ...currentAction,
        completed_at: "2026-01-20T00:00:00Z",
        completed_by: "user-1",
      };
      return Promise.resolve(ok(currentAction));
    }
    if (route.includes("/actions")) {
      return Promise.resolve(ok(currentAction));
    }
    return Promise.resolve(ok(baseVisit));
  });
  patchMock.mockResolvedValue(ok(baseVisit));
}

describe("visit schemas", () => {
  it("need a real date, and a follow-up needs a due date", () => {
    const visit = { branch: "", internal_notes: "", requirements: [] };
    expect(visitSchema.safeParse({ ...visit, visited_on: "2026-01-15" }).success).toBe(true);
    expect(visitSchema.safeParse({ ...visit, visited_on: "" }).success).toBe(false);
    expect(visitSchema.safeParse({ ...visit, visited_on: "15/01/2026" }).success).toBe(false);
    expect(visitActionSchema.safeParse({ description: "", due_on: "2026-02-01" }).success).toBe(
      false,
    );
    expect(visitActionSchema.safeParse({ description: "x" }).success).toBe(false);
    const finish = { internal_notes: "", due_on: "" };
    expect(finishVisitSchema.safeParse({ ...finish, follow_up: "" }).success).toBe(true);
    expect(finishVisitSchema.safeParse({ ...finish, follow_up: "Call" }).success).toBe(false);
  });
});

describe("StoresHome", () => {
  beforeEach(() => vi.clearAllMocks());

  it("lists earlier visits by month and offers known stores", async () => {
    mockApi(["internal.view", "catalog.write"]);
    render(<StoresHome projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "January 2026" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Acme Supplies" }).getAttribute("href")).toContain(
      "/projects/project-1/visits/visit-1",
    );
    expect(await screen.findByText("Last visit 15 Jan 2026")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Today" })).toBeNull();
  });

  it("shows forbidden state and no visit data without internal.view", async () => {
    mockApi(["project.view"]);
    render(<StoresHome projectId="project-1" />, { wrapper });
    expect(await screen.findByText(/only visible to internal/)).toBeTruthy();
    const paths = getMock.mock.calls.map((call) => String(call[0] ?? ""));
    for (const part of ["/visits", "/requirements", "/suppliers", "/options"])
      expect(paths.some((path) => path.includes(part))).toBe(false);
  });

  it("starts a visit at a known store in three taps, with its usual branch", async () => {
    mockApi(["internal.view", "catalog.write"]);
    render(<StoresHome projectId="project-1" />, { wrapper });
    fireEvent.click(await screen.findByRole("button", { name: "I’m here: Acme Supplies" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: "Kitchen flooring" }));
    await waitFor(() =>
      expect((screen.getByLabelText("Branch") as HTMLSelectElement).value).toBe("branch-1"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Start visit" }));
    await waitFor(() => expect(routerPush).toHaveBeenCalled());
    expect(postMock.mock.calls[0][1].body).toMatchObject({
      supplier: "supplier-1",
      branch: "branch-1",
      requirements: ["req-1"],
      options: [],
    });
    expect(postMock.mock.calls[0][1].body.visited_on).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(routerPush).toHaveBeenCalledWith("/projects/project-1/visits/visit-1?add=1");
  });

  it("asks for a room only when a chosen item has none", async () => {
    mockApi(["internal.view", "catalog.write"]);
    render(<StoresHome projectId="project-1" />, { wrapper });
    fireEvent.click(await screen.findByRole("button", { name: "I’m here: Acme Supplies" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: "Kitchen flooring" }));
    expect(screen.queryByRole("button", { name: "Choose rooms" })).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Loose lamp" }));
    fireEvent.click(await screen.findByRole("button", { name: "Choose rooms" }));
    fireEvent.click(await screen.findByRole("radio", { name: "Kitchen" }));
    await waitFor(() => expect(patchMock).toHaveBeenCalled());
    expect(patchMock.mock.calls[0][1]).toMatchObject({
      params: { path: { id: "req-2" } },
      body: { room: "room-1" },
    });
  });

  it("keeps an unfinished start after a reload, and forgets it when closed", async () => {
    mockApi(["internal.view", "catalog.write"]);
    const first = render(<StoresHome projectId="project-1" start={{ optionId: "option-1" }} />, {
      wrapper,
    });
    fireEvent.click(await screen.findByRole("button", { name: /^Acme Supplies/ }));
    fireEvent.click(await screen.findByRole("checkbox", { name: "Kitchen flooring" }));
    first.unmount();
    render(<StoresHome projectId="project-1" />, { wrapper });
    const box = (await screen.findByRole("checkbox", {
      name: "Kitchen flooring",
    })) as HTMLInputElement;
    expect(box.checked).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(window.sessionStorage.length).toBe(0));
  });
});

describe("VisitSession", () => {
  beforeEach(() => vi.clearAllMocks());

  async function open(capabilities = ["internal.view", "catalog.write", "media.upload"]) {
    mockApi(capabilities);
    render(<VisitSession projectId="project-1" visitId="visit-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Acme Supplies" })).toBeTruthy();
  }

  it("shows items with their room, products and follow-ups", async () => {
    await open();
    expect(await screen.findByRole("link", { name: "Kitchen flooring" })).toBeTruthy();
    expect(await screen.findByText("Kitchen")).toBeTruthy();
    expect(await screen.findByRole("link", { name: "Oak option" })).toBeTruthy();
    fireEvent.click(
      await screen.findByRole("button", { name: "Mark as done: Send revised quote" }),
    );
    await waitFor(() =>
      expect(postMock).toHaveBeenCalledWith(
        "/api/v1/projects/{project_id}/visits/{visit_id}/actions/{id}/complete/",
        expect.anything(),
      ),
    );
  });

  it("offers no changes to a viewer inside the project", async () => {
    await open(["internal.view"]);
    expect(screen.queryByRole("button", { name: "Add product" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Finish visit" })).toBeNull();
  });

  it("opens the Add sheet with the visit, its store and the only item", async () => {
    mockApi(["internal.view", "catalog.write", "media.upload"]);
    const opened = vi.fn();
    render(
      <AddProvider
        sheet={({ start }) => {
          if (start) opened(start);
          return null;
        }}
      >
        <VisitSession projectId="project-1" visitId="visit-1" addNow />
      </AddProvider>,
      { wrapper },
    );
    const start = { visitId: "visit-1", supplierId: "supplier-1", itemId: "req-1" };
    // At once after starting a visit, and again from the button.
    await waitFor(() => expect(opened).toHaveBeenCalledWith(start));
    opened.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(opened).toHaveBeenCalledWith(start);
  });

  it("finishes with a note and a follow-up one week away", async () => {
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Finish visit" }));
    fireEvent.change(await screen.findByLabelText("Notes (optional)"), {
      target: { value: "Good range" },
    });
    fireEvent.change(screen.getByLabelText("Anything to follow up? (optional)"), {
      target: { value: "Ask for a sample" },
    });
    const finish = screen.getAllByRole("button", { name: "Finish visit" }).at(-1);
    fireEvent.click(finish as HTMLElement);
    await waitFor(() =>
      expect(routerPush).toHaveBeenCalledWith("/projects/project-1/visits"),
    );
    const followUp = postMock.mock.calls[0][1].body as { description: string; due_on: string };
    expect(followUp.description).toBe("Ask for a sample");
    expect(new Date(followUp.due_on).getTime()).toBeGreaterThan(Date.now() + 5 * 86_400_000);
    // Links are untouched: only the note is sent.
    expect(patchMock.mock.calls[0][1].body).toEqual({ internal_notes: "Good range" });
  });
});
