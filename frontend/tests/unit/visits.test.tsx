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

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: routerPush }) }));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: patchMock, DELETE: vi.fn() },
  };
});

import { VisitDetail, VisitsList } from "@/features/visits";
import { visitActionSchema, visitSchema } from "@/features/visits/schemas";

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
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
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

describe("visit zod schemas", () => {
  it("supplier and visited_on required; action description and due_on required", () => {
    expect(
      visitSchema.safeParse({ supplier: "s1", visited_on: "2026-01-15" })
        .success,
    ).toBe(true);
    expect(
      visitSchema.safeParse({ supplier: "", visited_on: "2026-01-15" }).success,
    ).toBe(false);
    expect(
      visitSchema.safeParse({ supplier: "s1", visited_on: "" }).success,
    ).toBe(false);
    expect(
      visitSchema.safeParse({ supplier: "s1", visited_on: "15/01/2026" })
        .success,
    ).toBe(false);
    expect(
      visitActionSchema.safeParse({ description: "x", due_on: "2026-02-01" })
        .success,
    ).toBe(true);
    expect(
      visitActionSchema.safeParse({ description: "", due_on: "2026-02-01" })
        .success,
    ).toBe(false);
    expect(visitActionSchema.safeParse({ description: "x" }).success).toBe(
      false,
    );
  });
});

describe("VisitsList", () => {
  beforeEach(() => vi.clearAllMocks());

  it("renders visits for internal members", async () => {
    mockApi(["internal.view", "catalog.write"]);
    render(<VisitsList projectId="project-1" />, { wrapper });
    expect(await screen.findByText(/Acme Supplies — 2026-01-15/)).toBeTruthy();
    expect(screen.getByText(/Discussed timber prices/)).toBeTruthy();
  });

  it("shows forbidden state and no visit data without internal.view", async () => {
    mockApi(["project.view"]);
    render(<VisitsList projectId="project-1" />, { wrapper });
    expect(await screen.findByText(/only visible to internal/)).toBeTruthy();
    expect(screen.queryByText(/Discussed timber prices/)).toBeNull();
    // No visit/supplier/option/requirement fetches fire for external members.
    const paths = getMock.mock.calls.map((call) => String(call[0] ?? ""));
    expect(paths.some((p) => p.includes("/visits"))).toBe(false);
    expect(paths.some((p) => p.includes("/requirements"))).toBe(false);
    expect(paths.some((p) => p.includes("/suppliers"))).toBe(false);
    expect(paths.some((p) => p.includes("/options"))).toBe(false);
  });

  it("prefilled supplier/option from shortcuts are submitted on create", async () => {
    mockApi(["internal.view", "catalog.write"]);
    render(
      <VisitsList
        projectId="project-1"
        initialSupplierId="supplier-1"
        initialOptionId="option-1"
      />,
      {
        wrapper,
      },
    );
    // Wait until async option lists have rendered, then submit untouched.
    await waitFor(() => {
      expect(
        (screen.getByLabelText("Alternatives to compare") as HTMLSelectElement)
          .options.length,
      ).toBeGreaterThan(0);
    });
    fireEvent.click(screen.getByRole("button", { name: "Create visit" }));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    const body = postMock.mock.calls.at(-1)?.[1]?.body as Record<
      string,
      unknown
    >;
    expect(body.supplier).toBe("supplier-1");
    expect(body.options).toEqual(["option-1"]);
    expect(routerPush).toHaveBeenCalledWith(
      "/projects/project-1/visits/visit-1",
    );
  });

  it("narrows renovation items and alternatives by the selected room and type", async () => {
    mockApi(["internal.view", "catalog.write"]);
    render(<VisitsList projectId="project-1" />, { wrapper });
    fireEvent.click(
      await screen.findByRole("button", { name: "Start a store visit" }),
    );
    await screen.findByRole("dialog");
    fireEvent.change(screen.getByLabelText("Room"), {
      target: { value: "room-1" },
    });
    fireEvent.change(screen.getByLabelText("Renovation type"), {
      target: { value: "category-1" },
    });
    const items = screen.getByLabelText(
      "Renovation items",
    ) as HTMLSelectElement;
    await waitFor(() => expect(items.options.length).toBeGreaterThan(0));
    expect(
      Array.from(items.options).map((option) => option.textContent),
    ).toContain("Kitchen flooring");
    const alternatives = screen.getByLabelText(
      "Alternatives to compare",
    ) as HTMLSelectElement;
    expect(
      Array.from(alternatives.options).map((option) => option.textContent),
    ).toContain("Oak option");
  });
});

describe("VisitDetail", () => {
  beforeEach(() => vi.clearAllMocks());

  it("renders linked names and completes an action", async () => {
    mockApi(["internal.view", "catalog.write", "media.upload"]);
    render(<VisitDetail projectId="project-1" visitId="visit-1" />, {
      wrapper,
    });
    expect(await screen.findByText(/Send revised quote/)).toBeTruthy();
    expect(screen.getAllByText(/Kitchen flooring/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Oak option/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Complete action" }));
    await waitFor(() => {
      expect(postMock).toHaveBeenCalledWith(
        "/api/v1/projects/{project_id}/visits/{visit_id}/actions/{id}/complete/",
        expect.anything(),
      );
    });
  });

  it("editing a visit preserves branch and requirement/option links", async () => {
    mockApi(["internal.view", "catalog.write", "media.upload"]);
    render(<VisitDetail projectId="project-1" visitId="visit-1" />, {
      wrapper,
    });
    expect(await screen.findByText(/Send revised quote/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Edit visit" }));
    expect(
      await screen.findByRole("option", { name: "Oak option" }),
    ).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Internal notes (optional)"), {
      target: { value: "Updated note" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save visit" }));
    await waitFor(() => expect(patchMock).toHaveBeenCalled());
    const body = patchMock.mock.calls.at(-1)?.[1]?.body as Record<
      string,
      unknown
    >;
    expect(body.branch).toBe("branch-1");
    expect(body.requirements).toEqual(["req-1"]);
    expect(body.options).toEqual(["option-1"]);
    expect(body.internal_notes).toBe("Updated note");
  });
});
