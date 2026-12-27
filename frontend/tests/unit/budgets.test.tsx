import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock, patchMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  patchMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: patchMock, DELETE: vi.fn() },
  };
});

import { BudgetPage, DashboardBudgetBlock } from "@/features/budgets";
import {
  allocationCreateSchema,
  nonNegativeDecimalString,
} from "@/features/budgets/schemas";

afterEach(() => cleanup());

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

const row = (overrides: Record<string, unknown> = {}) => ({
  scope: "project",
  category_id: null,
  category_name: null,
  room_id: null,
  room_name: null,
  allocation_id: null,
  planned: "1000.00",
  estimated: "20.00",
  approved: "30.00",
  committed: "10.00",
  actual: "12.00",
  forecast: "60.00",
  remaining: "940.00",
  remaining_after_contingency: "890.00",
  contingency_amount: "50.00",
  unallocated: "2.00",
  ...overrides,
});

const summary = {
  currency: "GBP",
  price_basis: "inclusive",
  unpriced_requirements: 2,
  foreign_currency_prices: 1,
  project: row(),
  categories: [
    row({
      scope: "category",
      category_id: "cat-1",
      category_name: "Kitchen",
      actual: null,
      unallocated: null,
      remaining_after_contingency: null,
    }),
  ],
  rooms: [
    row({
      scope: "room",
      room_id: null,
      room_name: "No room",
      actual: null,
      unallocated: null,
      remaining_after_contingency: null,
    }),
  ],
};

function mockApi(capabilities: string[]) {
  getMock.mockImplementation((path: string) => {
    const route = String(path ?? "");
    if (route === "/api/v1/projects/{id}/") {
      return Promise.resolve(
        ok({
          id: "project-1",
          name: "House",
          status: "active",
          currency: "GBP",
          price_basis: "inclusive",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
          my_membership: { id: "m1", role: "owner", capabilities },
        }),
      );
    }
    if (route === "/api/v1/projects/{project_id}/budget/") {
      return Promise.resolve(ok(summary));
    }
    if (route.includes("/budget/allocations")) {
      return Promise.resolve(
        ok({ count: 0, next: null, previous: null, results: [] }),
      );
    }
    if (route.includes("/categories")) {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [{ id: "cat-1", project: "project-1", name: "Kitchen" }],
        }),
      );
    }
    if (route.includes("/rooms")) {
      return Promise.resolve(
        ok({ count: 0, next: null, previous: null, results: [] }),
      );
    }
    return Promise.resolve(
      ok({ count: 0, next: null, previous: null, results: [] }),
    );
  });
}

describe("budget schemas", () => {
  it("accepts non-negative decimal strings and rejects negatives/junk", () => {
    expect(nonNegativeDecimalString.safeParse("0").success).toBe(true);
    expect(nonNegativeDecimalString.safeParse("10.50").success).toBe(true);
    expect(nonNegativeDecimalString.safeParse("-1").success).toBe(false);
    expect(nonNegativeDecimalString.safeParse("abc").success).toBe(false);
    expect(nonNegativeDecimalString.safeParse("1.234").success).toBe(false);
  });

  it("enforces scope combos and project-only contingency", () => {
    expect(
      allocationCreateSchema.safeParse({ scope: "category", amount: "10.00" })
        .success,
    ).toBe(false);
    expect(
      allocationCreateSchema.safeParse({
        scope: "category",
        category: "cat-1",
        amount: "10.00",
        contingency_amount: "5.00",
      }).success,
    ).toBe(false);
    expect(
      allocationCreateSchema.safeParse({
        scope: "project",
        amount: "10.00",
        contingency_amount: "5.00",
      }).success,
    ).toBe(true);
    // Zero contingency in any textual form is allowed off project scope.
    for (const zero of ["0", "0.0", "0.00", "00.00"]) {
      expect(
        allocationCreateSchema.safeParse({
          scope: "category",
          category: "cat-1",
          amount: "10.00",
          contingency_amount: zero,
        }).success,
      ).toBe(true);
    }
  });
});

describe("BudgetPage", () => {
  it("renders headline, warnings, tax label and breakdowns for budget.view", async () => {
    mockApi(["budget.view", "budget.manage"]);
    render(<BudgetPage projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Budget" })).toBeTruthy();
    expect(screen.getAllByText(/60\.00/).length).toBeGreaterThan(0);
    expect(screen.getByText(/inc\. tax/)).toBeTruthy();
    expect(screen.getByText(/2 items have no price yet/)).toBeTruthy();
    expect(screen.getByText(/1 price is in another currency/)).toBeTruthy();
    expect(screen.getByText("Kitchen")).toBeTruthy();
    expect(screen.getByText("No room")).toBeTruthy();
    for (const name of ["Set total budget", "Set budget for Kitchen"])
      expect(screen.getByRole("button", { name })).toBeTruthy();
  });

  it("is read-only for budget.view without budget.manage (editor)", async () => {
    mockApi(["budget.view"]);
    render(<BudgetPage projectId="project-1" />, { wrapper });
    expect(await screen.findByText("Kitchen")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /budget/i })).toBeNull();
  });

  it("fires NO budget query without budget.view", async () => {
    mockApi(["project.view"]);
    getMock.mockClear();
    render(<BudgetPage projectId="project-1" />, { wrapper });
    expect(await screen.findByText("The budget has not been shared with you.")).toBeTruthy();
    const budgetCalls = getMock.mock.calls.filter((c) =>
      String(c[0]).includes("/budget"),
    );
    expect(budgetCalls).toHaveLength(0);
  });
});

describe("DashboardBudgetBlock", () => {
  it("renders nothing and fetches nothing when disabled", () => {
    mockApi(["project.view"]);
    getMock.mockClear();
    const { container } = render(
      <DashboardBudgetBlock projectId="project-1" enabled={false} />,
      {
        wrapper,
      },
    );
    expect(container.textContent).toBe("");
    const budgetCalls = getMock.mock.calls.filter((c) =>
      String(c[0]).includes("/budget"),
    );
    expect(budgetCalls).toHaveLength(0);
  });
});
