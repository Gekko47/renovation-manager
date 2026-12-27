import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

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

import { OrderDetail, OrdersList } from "@/features/purchasing";
import { createOrderSchema, positiveDecimal } from "@/features/purchasing/schemas";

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
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

const baseOrder = {
  id: "order-1",
  project: "project-1",
  supplier: "supplier-1",
  reference: "PO-0001",
  status: "draft",
  ordered_on: null,
  expected_on: null,
  delivery_charge: "0.00",
  actual_total: null,
  internal_notes: "",
  created_by: "user-1",
  subtotal: "20.00",
  computed_total: "20.00",
  effective_total: "20.00",
  total: "20.00",
  foreign_currency_prices: 0,
  lines: [
    {
      id: "line-1",
      project: "project-1",
      order: "order-1",
      decision: "decision-1",
      requirement: "req-1",
      offer: "offer-1",
      description: "Kitchen units",
      quantity: "2.000",
      unit: "each",
      unit_price: "10.0000",
      currency: "GBP",
      tax_basis: "inclusive",
      tax_rate: "20.00",
      product_snapshot: { schema_version: 1 },
      position: 0,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ],
  deliveries: [],
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function mockApi(capabilities: string[], order: Record<string, unknown> = baseOrder) {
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
    if (route === "/api/v1/projects/{project_id}/purchase-orders/") {
      return Promise.resolve(ok({ count: 1, next: null, previous: null, results: [order] }));
    }
    if (route === "/api/v1/projects/{project_id}/purchase-orders/{id}/") {
      return Promise.resolve(ok(order));
    }
    if (route.includes("approved-items")) {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [
            {
              decision: "decision-1",
              requirement: "req-1",
              requirement_name: "Kitchen units",
              option: "option-1",
              option_name: "Option A",
              quantity: "2.000",
              remaining_quantity: "2.000",
              offer: "offer-1",
              unit_price: "10.0000",
              currency: "GBP",
              tax_basis: "inclusive",
              tax_rate: "20.00",
              unpriced: false,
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
          results: [{ id: "supplier-1", project: "project-1", name: "Acme", supplier_type: "retailer" }],
        }),
      );
    }
    if (route.includes("/assets")) {
      return Promise.resolve(ok({ count: 0, next: null, previous: null, results: [] }));
    }
    return Promise.resolve(ok({ count: 0, next: null, previous: null, results: [] }));
  });
}

describe("purchasing schemas", () => {
  it("requires a supplier", () => {
    expect(createOrderSchema.safeParse({ supplier: "" }).success).toBe(false);
    expect(createOrderSchema.safeParse({ supplier: "s1" }).success).toBe(true);
  });

  it("positiveDecimal rejects zero and non-numbers", () => {
    expect(positiveDecimal.safeParse("0").success).toBe(false);
    expect(positiveDecimal.safeParse("abc").success).toBe(false);
    expect(positiveDecimal.safeParse("1.5").success).toBe(true);
  });
});

describe("OrdersList capability gating", () => {
  it("renders orders for a member with orders.view", async () => {
    mockApi(["orders.view", "orders.write"]);
    render(<OrdersList projectId="project-1" />, { wrapper });
    expect(await screen.findByText("PO-0001")).toBeTruthy();
  });

  it("fires NO orders query without orders.view", async () => {
    mockApi(["project.view"]);
    getMock.mockClear();
    render(<OrdersList projectId="project-1" />, { wrapper });
    expect(await screen.findByText("Orders have not been shared with you.")).toBeTruthy();
    const orderCalls = getMock.mock.calls.filter((c) => String(c[0]).includes("purchase-orders"));
    expect(orderCalls).toHaveLength(0);
  });
});

describe("OrderDetail price redaction", () => {
  it("shows backend totals with tax label when prices are present", async () => {
    mockApi(["orders.view"]);
    render(<OrderDetail projectId="project-1" orderId="order-1" />, { wrapper });
    expect(await screen.findByText("Order total")).toBeTruthy();
    expect(screen.getAllByText("20.00").length).toBeGreaterThan(0);
    expect(screen.getByText("GBP, inc. tax")).toBeTruthy();
  });

  it("keeps the foreign-currency note outside the totals list", async () => {
    mockApi(["orders.view", "prices.view"], { ...baseOrder, foreign_currency_prices: 1 });
    render(<OrderDetail projectId="project-1" orderId="order-1" />, { wrapper });
    const note = await screen.findByText(/1 item is in another currency/);
    // A <dl> may only hold term/description groups (axe: definition-list).
    expect(note.closest("dl")).toBeNull();
  });

  it("shows prices-hidden notice when totals are stripped", async () => {
    const redacted = { ...baseOrder } as Record<string, unknown>;
    delete redacted.computed_total;
    delete redacted.subtotal;
    delete redacted.effective_total;
    delete redacted.total;
    redacted.lines = [
      { ...(baseOrder.lines[0] as Record<string, unknown>) },
    ];
    delete (redacted.lines as Record<string, unknown>[])[0].unit_price;
    mockApi(["orders.view"], redacted);
    render(<OrderDetail projectId="project-1" orderId="order-1" />, { wrapper });
    await waitFor(() => expect(screen.getByText("Prices have not been shared with you.")).toBeTruthy());
  });
});
