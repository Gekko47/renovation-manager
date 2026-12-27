import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock } = vi.hoisted(() => ({ getMock: vi.fn() }));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: vi.fn(), PATCH: vi.fn() },
  };
});

import { ItemDetail } from "@/features/requirements";
import { requirementSchema, roomSchema } from "@/features/requirements/schemas";
import { ToastProvider } from "@/components/ui/toast";
import { formatDecimalString, formatMoney } from "@/lib/money";

afterEach(() => cleanup());

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>{children}</ToastProvider>
    </QueryClientProvider>
  );
}

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

function mockApi(capabilities: string[], requirement: Record<string, unknown>) {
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
    if (route.endsWith("/comparison/"))
      return Promise.resolve(ok({ project_currency: "EUR", options: [], where_to_buy: [] }));
    if (route.includes("/requirements/{id}/history/")) return Promise.resolve(ok([]));
    if (route.includes("/requirements/{id}/")) return Promise.resolve(ok(requirement));
    if (route.includes("/categories/") || route.includes("/rooms/")) {
      return Promise.resolve(ok({ count: 0, next: null, previous: null, results: [] }));
    }
    return Promise.resolve(ok({}));
  });
}

const baseRequirement = {
  id: "req-1",
  project: "project-1",
  room: null,
  category: "cat-1",
  name: "Worktop",
  description: "",
  quantity: "1.000",
  unit: "each",
  priority: "normal",
  status: "to_research",
  status_before_pause: null,
  estimated_unit_cost: "10.5000",
  needed_by: null,
  allow_multiple_selections: false,
  installation_notes: "",
  technical_notes: "",
  internal_notes: "secret",
  archived_at: null,
  archived_by: null,
  allowed_transitions: ["researching", "on_hold"],
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

describe("requirement/room zod schemas", () => {
  it("quantity must be a positive decimal string", () => {
    const base = { name: "X", category: "cat-1", quantity: "1", unit: "each", priority: "normal" };
    expect(requirementSchema.safeParse(base).success).toBe(true);
    expect(requirementSchema.safeParse({ ...base, quantity: "0" }).success).toBe(false);
    expect(requirementSchema.safeParse({ ...base, quantity: "-1" }).success).toBe(false);
    expect(requirementSchema.safeParse({ ...base, quantity: "abc" }).success).toBe(false);
    expect(requirementSchema.safeParse({ ...base, unit: "bogus" }).success).toBe(false);
    expect(requirementSchema.safeParse({ ...base, estimated_unit_cost: "-5" }).success).toBe(false);
  });

  it("room level max 40 and room_type enum; the name may be left out", () => {
    expect(roomSchema.safeParse({ name: "", room_type: "kitchen" }).success).toBe(true);
    expect(roomSchema.safeParse({ name: "R", room_type: "" }).success).toBe(false);
    expect(roomSchema.safeParse({ name: "R", room_type: "kitchen", level: "x".repeat(40) }).success).toBe(true);
    expect(roomSchema.safeParse({ name: "R", room_type: "kitchen", level: "x".repeat(41) }).success).toBe(false);
    expect(roomSchema.safeParse({ name: "R", room_type: "bogus" }).success).toBe(false);
  });
});

describe("money display helper (no arithmetic)", () => {
  it("formats decimal strings textually", () => {
    expect(formatMoney("10.5")).toBe("10.50");
    expect(formatMoney("1234.5678")).toBe("1,234.56");
    expect(formatDecimalString("2.5", 3)).toBe("2.500");
    expect(formatMoney(null)).toBe("—");
    expect(formatMoney("")).toBe("—");
  });
});

describe("requirement detail capability gating + transitions + redaction", () => {
  beforeEach(() => getMock.mockReset());

  it("catalog.write sees transition options from allowed_transitions only", async () => {
    mockApi(["project.view", "catalog.write", "internal.view"], baseRequirement);
    render(<ItemDetail projectId="project-1" reqId="req-1" />, { wrapper });
    fireEvent.keyDown(await screen.findByRole("button", { name: "Item options" }), {
      key: "Enter",
    });
    fireEvent.click(await screen.findByRole("menuitem", { name: "Change status" }));
    expect(await screen.findByLabelText("Move to status")).toBeTruthy();
    const select = screen.getByLabelText("Move to status") as HTMLSelectElement;
    const options = Array.from(select.options).map((o) => o.value);
    expect(options).toEqual(["researching", "on_hold"]);
    expect(screen.getByText("secret")).toBeTruthy();
  });

  it("without catalog.write no transition control; external payload has no internal fields", async () => {
    const externalReq = { ...baseRequirement };
    delete (externalReq as Record<string, unknown>).internal_notes;
    delete (externalReq as Record<string, unknown>).estimated_unit_cost;
    mockApi(["project.view"], externalReq);
    render(<ItemDetail projectId="project-1" reqId="req-1" />, { wrapper });
    expect(await screen.findByText("Worktop")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Change status" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Item options" })).toBeNull();
    expect(screen.queryByText("secret")).toBeNull();
    expect(screen.queryByText("History")).toBeNull();
    // Visits and history are internal: nothing is requested, not just hidden.
    const paths = getMock.mock.calls.map((call) => String(call[0]));
    expect(paths.some((path) => /history|visits/.test(path))).toBe(false);
  });

  it("groups prices by store and links to the store for internal members only", async () => {
    const stores = [
      {
        supplier: { id: "s1", name: "Tile Depot", website: "", phone: "", email: "" },
        branch: { id: "b1", name: "North", address: "" },
        offers: [
          {
            offer_id: "of-1",
            option_id: "opt-1",
            option_name: "Oak 40mm",
            option_status: "approved",
            is_preferred: true,
            availability: "in_stock",
            lead_time_days: null,
            converted_unit_price: "42.0000",
            captured_on: "2026-01-01",
            unpriced: false,
          },
        ],
      },
    ];
    for (const internal of [true, false]) {
      mockApi(
        internal ? ["project.view", "internal.view"] : ["project.view"],
        baseRequirement,
      );
      const base = getMock.getMockImplementation()!;
      getMock.mockImplementation((path: string) =>
        String(path ?? "").endsWith("/comparison/")
          ? Promise.resolve(
              ok({ project_currency: "EUR", options: [], where_to_buy: stores }),
            )
          : base(path),
      );
      const view = render(<ItemDetail projectId="project-1" reqId="req-1" />, {
        wrapper,
      });
      const list = await screen.findByRole("list", { name: "Where to buy" });
      expect(list.textContent).toContain("Tile Depot, North");
      expect(list.textContent).toContain("42.00 EUR / each");
      const link = screen.queryByRole("link", { name: "Tile Depot" });
      expect(link?.getAttribute("href") ?? null).toBe(
        internal ? "/projects/project-1/suppliers/s1" : null,
      );
      view.unmount();
    }
  });
});
