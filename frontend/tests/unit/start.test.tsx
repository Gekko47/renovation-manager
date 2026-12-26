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
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { pushMock, replaceMock, getMock, postMock, params } = vi.hoisted(() => ({
  pushMock: vi.fn(),
  replaceMock: vi.fn(),
  getMock: vi.fn(),
  postMock: vi.fn(),
  params: { value: "" },
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
  usePathname: () => "/projects",
  useSearchParams: () => new URLSearchParams(params.value),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, api: { GET: getMock, POST: postMock } };
});

import { writePreferences } from "@/features/navigation/storage";
import { ProjectsHome } from "@/features/start";
import { currencyForTimeZone } from "@/features/start/region";

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

const ok = (data: unknown) => ({
  data,
  error: undefined,
  response: { ok: true, status: 200 },
});

const project = (id: number, extra: object = {}) => ({
  id: `project-${id}`,
  name: `Project ${id}`,
  description: "",
  address: "",
  status: "active",
  my_role: "owner",
  ...extra,
});

function mockApi(projects: object[], canCreate = true) {
  getMock.mockImplementation(async (path: string) => {
    if (path === "/api/v1/auth/me/")
      return ok({ id: "user-1", can_create_projects: canCreate });
    if (path === "/api/v1/projects/")
      return ok({ count: projects.length, results: projects });
    if (path.endsWith("/dashboard/"))
      return ok({
        by_room: [
          { room_id: "r1", total: 4, decided: 3, needs_decision: 1 },
          { room_id: null, total: 2, decided: 0, needs_decision: 1 },
        ],
      });
    return ok({ count: 0, results: [] });
  });
}

beforeEach(() => {
  window.localStorage.clear();
  params.value = "";
  for (const mock of [pushMock, replaceMock, getMock, postMock]) mock.mockReset();
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("currencyForTimeZone", () => {
  it("knows common zones and leaves the rest to the server", () => {
    expect(currencyForTimeZone("Europe/Dublin")).toBe("EUR");
    expect(currencyForTimeZone("Europe/London")).toBe("GBP");
    expect(currencyForTimeZone("Australia/Perth")).toBe("AUD");
    expect(currencyForTimeZone("Europe/Kyiv")).toBeUndefined();
    expect(currencyForTimeZone("")).toBeUndefined();
  });
});

describe("ProjectsHome", () => {
  it("offers the last-opened project with its progress", async () => {
    writePreferences("user-1", { lastProjectId: "project-2" });
    mockApi([project(1), project(2)]);
    render(<ProjectsHome />, { wrapper });
    expect(await screen.findByText("Continue with")).toBeTruthy();
    const bar = await screen.findByRole("progressbar", { name: "Items decided" });
    expect(bar.getAttribute("aria-valuenow")).toBe("3");
    expect(bar.getAttribute("aria-valuemax")).toBe("6");
    expect(screen.getByText("2 items need a decision")).toBeTruthy();
  });

  it("ignores a remembered project that is no longer in the list", async () => {
    writePreferences("user-1", { lastProjectId: "project-9" });
    mockApi([project(1), project(2)]);
    render(<ProjectsHome />, { wrapper });
    await screen.findByText("Project 1");
    expect(screen.queryByText("Continue with")).toBeNull();
  });

  it("searches long lists and keeps archived projects apart", async () => {
    mockApi([
      ...Array.from({ length: 7 }, (_, index) => project(index + 1)),
      project(8, { status: "archived", name: "Old flat" }),
    ]);
    render(<ProjectsHome />, { wrapper });
    fireEvent.change(await screen.findByLabelText("Find a project"), {
      target: { value: "project 3" },
    });
    expect(screen.getByText("Project 3")).toBeTruthy();
    expect(screen.queryByText("Project 1")).toBeNull();
    expect(
      within(screen.getByRole("group")).getByText("Old flat"),
    ).toBeTruthy();
  });

  it("explains what to do without permission to create projects", async () => {
    mockApi([], false);
    render(<ProjectsHome />, { wrapper });
    expect(await screen.findByText(/Ask the project owner/)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("new project", () => {
  function openMoneyStep() {
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "  House  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    return screen.findByLabelText("Currency");
  }

  it("creates the project with regional defaults, adds rooms and opens them", async () => {
    vi.spyOn(Intl, "DateTimeFormat").mockReturnValue({
      resolvedOptions: () => ({ timeZone: "Europe/Dublin" }),
    } as unknown as Intl.DateTimeFormat);
    mockApi([]);
    postMock.mockResolvedValue(ok({ id: "project-9" }));
    render(<ProjectsHome />, { wrapper });
    fireEvent.click(
      await screen.findByRole("button", { name: "Create your first project" }),
    );
    const currency = (await openMoneyStep()) as HTMLInputElement;
    expect(currency.value).toBe("EUR");
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));

    fireEvent.click(await screen.findByLabelText("Kitchen"));
    expect(postMock.mock.calls[0]).toEqual([
      "/api/v1/projects/",
      {
        body: {
          name: "House",
          currency: "EUR",
          price_basis: "inclusive",
          timezone: "Europe/Dublin",
        },
      },
    ]);
    expect(pushMock).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Add selected room" }));
    await waitFor(() =>
      expect(pushMock).toHaveBeenCalledWith("/projects/project-9/rooms"),
    );
    expect(postMock).toHaveBeenCalledTimes(2);
  });

  it("needs a name, keeps the values after an error, and can skip rooms", async () => {
    params.value = "new=1";
    mockApi([project(1)]);
    render(<ProjectsHome />, { wrapper });
    fireEvent.click(await screen.findByRole("button", { name: "Next" }));
    expect(await screen.findByText("Enter a project name.")).toBeTruthy();

    const currency = await openMoneyStep();
    fireEvent.change(currency, { target: { value: "usd" } });
    postMock.mockRejectedValueOnce(new Error("network down"));
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Could not create the project.",
    );
    expect((currency as HTMLInputElement).value).toBe("usd");

    postMock.mockResolvedValueOnce(ok({ id: "project-9" }));
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    fireEvent.click(await screen.findByRole("button", { name: "Skip for now" }));
    expect(postMock.mock.calls[1][1].body.currency).toBe("USD");
    expect(pushMock).toHaveBeenCalledWith("/projects/project-9/rooms");
  });
});
