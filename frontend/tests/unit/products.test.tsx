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
  ComparisonView,
  OptionDetail,
  RequirementOptionsSection,
} from "@/features/products";
import {
  gtinCheckDigitOk,
  isValidBarcode,
  offerPriceSchema,
  offerSchema,
  optionSchema,
  specificationEntrySchema,
} from "@/features/products/schemas";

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

const baseOption = {
  id: "option-1",
  project: "project-1",
  requirement: "req-1",
  is_draft: false,
  name: "Oak Worktop",
  description: "Solid oak worktop",
  manufacturer: "Acme Timber",
  model_number: "OW-2000",
  sku: "SKU-1",
  barcode: "5901234123457",
  range_name: "",
  variant: "",
  style: "",
  colour: "",
  colour_code: "",
  finish: "",
  material: "",
  width: "600.000",
  height: null,
  depth: null,
  dimension_unit: "mm",
  specifications: [{ name: "Length", value: "2000", unit: "mm" }],
  warranty_info: "",
  certifications: "",
  product_url: "https://example.com/oak-worktop",
  installation_notes: "",
  technical_notes: "",
  internal_notes: "internal only note",
  status: "candidate",
  rejection_reason: "",
  preferred_offer: "offer-1",
  archived_at: null,
  archived_by: null,
  allowed_transitions: ["shortlisted", "rejected"],
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const baseOffer = {
  id: "offer-1",
  project: "project-1",
  option: "option-1",
  supplier: "supplier-1",
  branch: "branch-1",
  supplier_sku: "SUP-1",
  availability: "in_stock",
  lead_time_days: 5,
  internal_notes: "",
  supplier_summary: {
    id: "supplier-1",
    name: "Acme Supplies",
    website: "",
    phone: "",
    email: "",
  },
  branch_summary: {
    id: "branch-1",
    name: "Acme Dublin",
    address: "1 Main Street",
  },
  archived_at: null,
  archived_by: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const basePrice = {
  id: "price-1",
  project: "project-1",
  offer: "offer-1",
  amount: "120.0000",
  currency: "EUR",
  tax_basis: "inclusive",
  tax_rate: "23.00",
  captured_on: "2026-01-10",
  valid_until: null,
  source: "manual",
  source_reference: "quote 42",
  created_by: "user-1",
  created_at: "2026-01-10T00:00:00Z",
  updated_at: "2026-01-10T00:00:00Z",
};

function comparisonOption(overrides: Record<string, unknown>) {
  return {
    id: "option-1",
    name: "Oak Worktop",
    manufacturer: "Acme Timber",
    model_number: "OW-2000",
    sku: "SKU-1",
    barcode: "5901234123457",
    status: "candidate",
    product_url: "https://example.com/oak-worktop",
    specifications: [{ name: "Length", value: "2000", unit: "mm" }],
    width: "600.000",
    height: null,
    depth: null,
    dimension_unit: "mm",
    preferred_offer_id: "offer-1",
    supplier: {
      id: "supplier-1",
      name: "Acme Supplies",
      website: "",
      phone: "",
      email: "",
    },
    branch: { id: "branch-1", name: "Acme Dublin", address: "" },
    price: { ...basePrice },
    converted_unit_price: "120.0000",
    line_total: "240.00",
    unpriced: false,
    ...overrides,
  };
}

let currentOption: Record<string, unknown>;
let currentComparison: Record<string, unknown>;
let optionsList: Record<string, unknown>[];

function mockApi(capabilities: string[], opts: { external?: boolean } = {}) {
  currentOption = { ...baseOption };
  if (opts.external) {
    delete currentOption.internal_notes;
  }
  optionsList = [currentOption];
  currentComparison = {
    requirement_id: "req-1",
    requirement_name: "Worktop",
    quantity: "2.000",
    unit: "each",
    project_currency: "EUR",
    price_basis: "inclusive",
    foreign_currency_prices: 1,
    options: [
      comparisonOption({}),
      comparisonOption({
        id: "option-2",
        name: "Pine Worktop",
        price: null,
        converted_unit_price: null,
        line_total: null,
        unpriced: true,
        preferred_offer_id: null,
        supplier: null,
        branch: null,
      }),
      comparisonOption({
        id: "option-3",
        name: "Dollar Worktop",
        price: { ...basePrice, currency: "USD" },
        converted_unit_price: null,
        line_total: null,
        unpriced: true,
      }),
    ],
  };
  if (opts.external) {
    // Backend omits the price block entirely without prices.view.
    currentComparison.options = (
      currentComparison.options as Record<string, unknown>[]
    ).map((o) => ({
      ...o,
      price: null,
      converted_unit_price: null,
      line_total: null,
    }));
  }

  getMock.mockImplementation((path: string) => {
    const route = String(path ?? "");
    if (route === "/api/v1/projects/{id}/") {
      return Promise.resolve(
        ok({
          id: "project-1",
          name: "House",
          status: "active",
          currency: "EUR",
          price_basis: "inclusive",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
          my_membership: {
            id: "m1",
            role: opts.external ? "builder" : "owner",
            capabilities,
          },
        }),
      );
    }
    if (route.includes("/comparison/"))
      return Promise.resolve(ok(currentComparison));
    if (route.includes("/prices/")) {
      return Promise.resolve(
        ok({ count: 1, next: null, previous: null, results: [basePrice] }),
      );
    }
    if (route.includes("/offers/")) {
      return Promise.resolve(
        ok({ count: 1, next: null, previous: null, results: [baseOffer] }),
      );
    }
    if (route === "/api/v1/projects/{project_id}/options/{id}/")
      return Promise.resolve(ok(currentOption));
    if (route === "/api/v1/projects/{project_id}/options/") {
      return Promise.resolve(
        ok({
          count: optionsList.length,
          next: null,
          previous: null,
          results: optionsList,
        }),
      );
    }
    if (route.includes("/branches/")) {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [{ id: "branch-1", name: "Acme Dublin" }],
        }),
      );
    }
    if (route.includes("/suppliers/")) {
      return Promise.resolve(
        ok({
          count: 1,
          next: null,
          previous: null,
          results: [{ id: "supplier-1", name: "Acme Supplies" }],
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

  postMock.mockImplementation(
    (path: string, init?: { body?: Record<string, unknown> }) => {
      const route = String(path ?? "");
      const body = init?.body ?? {};
      if (route.includes("/status/")) {
        currentOption = {
          ...currentOption,
          status: body.to,
          rejection_reason:
            body.to === "rejected" ? String(body.reason ?? "") : "",
          allowed_transitions:
            body.to === "rejected"
              ? ["candidate"]
              : ["shortlisted", "rejected"],
        };
        return Promise.resolve(ok(currentOption));
      }
      if (route.includes("/preferred-offer/")) {
        currentOption = { ...currentOption, preferred_offer: body.offer };
        return Promise.resolve(ok(currentOption));
      }
      if (route.includes("/prices/"))
        return Promise.resolve(ok({ ...basePrice, ...body, id: "price-2" }));
      if (route.includes("/offers/"))
        return Promise.resolve(ok({ ...baseOffer, ...body, id: "offer-2" }));
      if (route.includes("/archive/")) {
        currentOption = {
          ...currentOption,
          archived_at: "2026-01-02T00:00:00Z",
        };
        return Promise.resolve(ok(currentOption));
      }
      if (route.includes("/restore/")) {
        currentOption = { ...currentOption, archived_at: null };
        return Promise.resolve(ok(currentOption));
      }
      return Promise.resolve(ok(currentOption));
    },
  );
  patchMock.mockResolvedValue(ok(currentOption));
}

/** Radix menus open on keyboard in jsdom, which has no pointer events. */
function openMenu(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name }), { key: "Enter" });
}

function submitSheet(name: string) {
  fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name }));
}

function fetchedPaths(): string[] {
  return getMock.mock.calls.map((call) => String(call[0] ?? ""));
}

describe("GTIN/barcode validation (ADR 0019 M9)", () => {
  it("check digit passes for valid 8/12/13/14-digit codes and fails when altered", () => {
    expect(gtinCheckDigitOk("96385074")).toBe(true);
    expect(gtinCheckDigitOk("96385075")).toBe(false);
    expect(gtinCheckDigitOk("036000291452")).toBe(true);
    expect(gtinCheckDigitOk("036000291453")).toBe(false);
    expect(gtinCheckDigitOk("5901234123457")).toBe(true);
    expect(gtinCheckDigitOk("5901234123458")).toBe(false);
    expect(gtinCheckDigitOk("10036000291459")).toBe(true);
    expect(gtinCheckDigitOk("10036000291458")).toBe(false);
  });

  it("barcode schema: GTIN lengths checked, other printable ≤64 accepted, blank allowed", () => {
    const base = { name: "Oak" };
    expect(optionSchema.safeParse({ ...base, barcode: "" }).success).toBe(true);
    expect(
      optionSchema.safeParse({ ...base, barcode: "5901234123457" }).success,
    ).toBe(true);
    expect(
      optionSchema.safeParse({ ...base, barcode: "5901234123458" }).success,
    ).toBe(false);
    expect(
      optionSchema.safeParse({ ...base, barcode: "96385074" }).success,
    ).toBe(true);
    expect(
      optionSchema.safeParse({ ...base, barcode: "96385075" }).success,
    ).toBe(false);
    expect(
      optionSchema.safeParse({ ...base, barcode: "ABC-123" }).success,
    ).toBe(true);
    expect(optionSchema.safeParse({ ...base, barcode: "12345" }).success).toBe(
      true,
    );
    expect(
      optionSchema.safeParse({ ...base, barcode: "123456789" }).success,
    ).toBe(true);
    expect(
      optionSchema.safeParse({ ...base, barcode: "x".repeat(64) }).success,
    ).toBe(true);
    expect(
      optionSchema.safeParse({ ...base, barcode: "x".repeat(65) }).success,
    ).toBe(false);
    expect(
      optionSchema.safeParse({ ...base, barcode: "bad\u0001code" }).success,
    ).toBe(false);
    // MINOR 9: spaces/control chars rejected (Python isprintable() is False
    // for space); surrounding whitespace is trimmed first.
    expect(
      optionSchema.safeParse({ ...base, barcode: "ABC 123" }).success,
    ).toBe(false);
    expect(
      optionSchema.safeParse({ ...base, barcode: "ABC\t123" }).success,
    ).toBe(false);
    expect(isValidBarcode("ABC 123")).toBe(false);
    expect(isValidBarcode(" 5901234123457 ")).toBe(true);
  });
});

describe("specifications, dimensions and product_url schemas", () => {
  it("specifications: ≤50 entries, strict keys, name/value required ≤200, unit ≤200", () => {
    const entry = { name: "Length", value: "2000", unit: "mm" };
    expect(specificationEntrySchema.safeParse(entry).success).toBe(true);
    expect(
      specificationEntrySchema.safeParse({
        name: "Length",
        value: "2000",
        extra: "x",
      }).success,
    ).toBe(false);
    expect(
      specificationEntrySchema.safeParse({ name: "", value: "2000" }).success,
    ).toBe(false);
    expect(
      specificationEntrySchema.safeParse({ name: "Length", value: "" }).success,
    ).toBe(false);
    expect(
      specificationEntrySchema.safeParse({ name: "x".repeat(201), value: "v" })
        .success,
    ).toBe(false);
    expect(
      specificationEntrySchema.safeParse({
        name: "n",
        value: "v",
        unit: "x".repeat(201),
      }).success,
    ).toBe(false);
    const fifty = Array.from({ length: 50 }, () => entry);
    const fiftyOne = Array.from({ length: 51 }, () => entry);
    expect(
      optionSchema.safeParse({ name: "Oak", specifications: fifty }).success,
    ).toBe(true);
    expect(
      optionSchema.safeParse({ name: "Oak", specifications: fiftyOne }).success,
    ).toBe(false);
  });

  it("dimensions ≥0 and product_url http(s) ≤500", () => {
    expect(optionSchema.safeParse({ name: "Oak", width: "0" }).success).toBe(
      true,
    );
    expect(optionSchema.safeParse({ name: "Oak", width: "12.5" }).success).toBe(
      true,
    );
    expect(optionSchema.safeParse({ name: "Oak", width: ".5" }).success).toBe(
      true,
    );
    expect(optionSchema.safeParse({ name: "Oak", width: "-1" }).success).toBe(
      false,
    );
    expect(
      optionSchema.safeParse({
        name: "Oak",
        product_url: "https://example.com/x",
      }).success,
    ).toBe(true);
    expect(
      optionSchema.safeParse({
        name: "Oak",
        product_url: "javascript:alert(1)",
      }).success,
    ).toBe(false);
    expect(
      optionSchema.safeParse({
        name: "Oak",
        product_url: `https://example.com/${"x".repeat(500)}`,
      }).success,
    ).toBe(false);
  });

  it("short text fields ≤200 (manufacturer/sku), name required", () => {
    expect(optionSchema.safeParse({ name: "" }).success).toBe(false);
    expect(
      optionSchema.safeParse({ name: "Oak", manufacturer: "x".repeat(201) })
        .success,
    ).toBe(false);
    expect(
      optionSchema.safeParse({ name: "Oak", sku: "x".repeat(200) }).success,
    ).toBe(true);
  });
});

describe("offer and price schemas", () => {
  const priceBase = {
    amount: "10.0000",
    currency: "EUR",
    captured_on: "2026-01-10",
  };

  it("price: amount ≥0, currency 3-letter upper-cased, tax_rate 0–100 nullable", () => {
    expect(offerPriceSchema.safeParse(priceBase).success).toBe(true);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, amount: "0" }).success,
    ).toBe(true);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, amount: "-1" }).success,
    ).toBe(false);
    // MINOR 9: decimal places capped to backend precision — amount ≤4dp
    // (DecimalField(12,4)), tax_rate ≤2dp (DecimalField(5,2)); ".5" accepted.
    expect(
      offerPriceSchema.safeParse({ ...priceBase, amount: "10.1234" }).success,
    ).toBe(true);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, amount: "10.12345" }).success,
    ).toBe(false);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, amount: ".5" }).success,
    ).toBe(true);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, tax_rate: "10.12" }).success,
    ).toBe(true);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, tax_rate: "10.123" }).success,
    ).toBe(false);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, tax_rate: ".5" }).success,
    ).toBe(true);
    const lowered = offerPriceSchema.safeParse({
      ...priceBase,
      currency: "eur",
    });
    expect(lowered.success).toBe(true);
    if (lowered.success) expect(lowered.data.currency).toBe("EUR");
    expect(
      offerPriceSchema.safeParse({ ...priceBase, currency: "EU" }).success,
    ).toBe(false);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, currency: "EURO" }).success,
    ).toBe(false);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, tax_rate: "" }).success,
    ).toBe(true);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, tax_rate: "100" }).success,
    ).toBe(true);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, tax_rate: "100.01" }).success,
    ).toBe(false);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, tax_rate: "-1" }).success,
    ).toBe(false);
  });

  it("price: valid_until ≥ captured_on and source_reference ≤200", () => {
    expect(
      offerPriceSchema.safeParse({ ...priceBase, valid_until: "2026-01-10" })
        .success,
    ).toBe(true);
    expect(
      offerPriceSchema.safeParse({ ...priceBase, valid_until: "2026-01-09" })
        .success,
    ).toBe(false);
    expect(
      offerPriceSchema.safeParse({
        ...priceBase,
        source_reference: "x".repeat(201),
      }).success,
    ).toBe(false);
    expect(
      offerPriceSchema.safeParse({
        ...priceBase,
        source_reference: "x".repeat(200),
      }).success,
    ).toBe(true);
  });

  it("offer: supplier required, lead_time_days whole ≥0", () => {
    expect(offerSchema.safeParse({ supplier: "s1" }).success).toBe(true);
    expect(offerSchema.safeParse({ supplier: "" }).success).toBe(false);
    expect(
      offerSchema.safeParse({ supplier: "s1", lead_time_days: "3" }).success,
    ).toBe(true);
    expect(
      offerSchema.safeParse({ supplier: "s1", lead_time_days: "-1" }).success,
    ).toBe(false);
    expect(
      offerSchema.safeParse({ supplier: "s1", lead_time_days: "1.5" }).success,
    ).toBe(false);
  });
});

describe("option detail capability gating and price redaction", () => {
  beforeEach(() => {
    getMock.mockReset();
    postMock.mockReset();
    patchMock.mockReset();
  });

  it("catalog.write + prices.view sees status actions, offers, prices with currency/tax label, and forms", async () => {
    mockApi([
      "project.view",
      "internal.view",
      "catalog.write",
      "prices.view",
      "media.upload",
    ]);
    render(<OptionDetail projectId="project-1" optionId="option-1" />, {
      wrapper,
    });
    expect(
      await screen.findByRole("heading", { name: "Oak Worktop" }),
    ).toBeTruthy();
    expect(screen.getByText("internal only note")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Shortlist" })).toBeTruthy();
    expect(await screen.findByRole("link", { name: "Acme Supplies, Acme Dublin" })).toBeTruthy();
    expect(screen.getByText(/120\.00 EUR inc\. tax/)).toBeTruthy();
    expect(screen.getByText(/Seen 10 Jan 2026/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "New price" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add store" })).toBeTruthy();
    expect(fetchedPaths().some((p) => p.includes("/prices/"))).toBe(true);
    const url = screen.getByRole("link", {
      name: "https://example.com/oak-worktop",
    });
    expect(url.getAttribute("rel")).toContain("noopener");
    expect(url.getAttribute("rel")).toContain("noreferrer");
    openMenu("Alternative options");
    for (const name of ["Edit", "Log a visit", "Reject", "Archive"])
      expect(await screen.findByRole("menuitem", { name })).toBeTruthy();
  });

  it("external member without prices.view: no price data, no write actions, no price fetch", async () => {
    mockApi(["project.view"], { external: true });
    render(<OptionDetail projectId="project-1" optionId="option-1" />, {
      wrapper,
    });
    expect(
      await screen.findByRole("heading", { name: "Oak Worktop" }),
    ).toBeTruthy();
    expect(screen.queryByText(/120\.00/)).toBeNull();
    expect(screen.queryByText("No price yet")).toBeNull();
    expect(screen.queryByText("internal only note")).toBeNull();
    expect(screen.queryByRole("button", { name: "Shortlist" })).toBeNull();
    expect(screen.queryByRole("button", { name: /options/i })).toBeNull();
    expect(screen.queryByRole("button", { name: "New price" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add store" })).toBeNull();
    expect(screen.queryByLabelText("Supplier")).toBeNull();
    expect(fetchedPaths().some((p) => p.includes("/prices/"))).toBe(false);
  });

  it("prices.view without catalog.write sees prices but no write actions", async () => {
    mockApi(["project.view", "internal.view", "prices.view"]);
    render(<OptionDetail projectId="project-1" optionId="option-1" />, {
      wrapper,
    });
    expect(await screen.findByText(/120\.00 EUR inc\. tax/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Shortlist" })).toBeNull();
    expect(screen.queryByRole("button", { name: "New price" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add store" })).toBeNull();
  });

  it("rejecting says what happens, takes a reason, and can be taken back", async () => {
    mockApi(["project.view", "internal.view", "catalog.write", "prices.view"]);
    render(<OptionDetail projectId="project-1" optionId="option-1" />, {
      wrapper,
    });
    await screen.findByRole("heading", { name: "Oak Worktop" });
    openMenu("Alternative options");
    fireEvent.click(await screen.findByRole("menuitem", { name: "Reject" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("Reject this alternative?");
    expect(dialog.textContent).toContain(
      "hidden from the list and the comparison",
    );
    fireEvent.change(within(dialog).getByLabelText("Reason (optional)"), {
      target: { value: "Too dark" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Reject" }));
    expect(await screen.findByText(/Reason for rejecting: Too dark/)).toBeTruthy();
    openMenu("Alternative options");
    expect(await screen.findByRole("menuitem", { name: "Consider again" })).toBeTruthy();
    const statusCall = postMock.mock.calls.find((c) =>
      String(c[0]).includes("/status/"),
    );
    expect(statusCall).toBeTruthy();
  });
});

describe("requirement options section and specifications editor", () => {
  beforeEach(() => {
    getMock.mockReset();
    postMock.mockReset();
    patchMock.mockReset();
  });

  it("lists options, shows rejected toggle, and the specifications editor adds/removes entries", async () => {
    mockApi(["project.view", "internal.view", "catalog.write", "prices.view"]);
    render(<RequirementOptionsSection projectId="project-1" reqId="req-1" />, {
      wrapper,
    });
    expect(
      await screen.findByRole("link", { name: "Oak Worktop" }),
    ).toBeTruthy();
    expect(screen.getByLabelText(/Show rejected alternatives/)).toBeTruthy();
    // One alternative leaves nothing to compare.
    expect(screen.queryByRole("link", { name: "Compare" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Add alternative" }));
    fireEvent.click(
      await screen.findByText("Add specification"),
    );
    expect(await screen.findByLabelText("Specification 1")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Specification 1"), {
      target: { value: "Length" },
    });
    fireEvent.change(screen.getByLabelText("Value 1"), {
      target: { value: "2000" },
    });
    fireEvent.click(screen.getByText("Add specification"));
    expect(await screen.findByLabelText("Specification 2")).toBeTruthy();
    fireEvent.click(
      screen.getByRole("button", { name: "Remove specification 1", hidden: true }),
    );
    await waitFor(() =>
      expect(screen.queryByLabelText("Specification 2")).toBeNull(),
    );
  });

  it("create form surfaces the GTIN check-digit error and does not POST", async () => {
    mockApi(["project.view", "internal.view", "catalog.write", "prices.view"]);
    render(<RequirementOptionsSection projectId="project-1" reqId="req-1" />, {
      wrapper,
    });
    fireEvent.click(
      await screen.findByRole("button", { name: "Add alternative" }),
    );
    expect(await screen.findByLabelText("Product name")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Product name"), {
      target: { value: "Bad GTIN" },
    });
    fireEvent.change(screen.getByLabelText("Barcode"), {
      target: { value: "5901234123458" },
    });
    submitSheet("Add alternative");
    expect(await screen.findByText(/GTIN check digit must pass/)).toBeTruthy();
    expect(
      postMock.mock.calls.some((c) => String(c[0]).includes("/options/")),
    ).toBe(false);
  });

  it("without catalog.write the create form is hidden", async () => {
    mockApi(["project.view", "internal.view", "prices.view"]);
    render(<RequirementOptionsSection projectId="project-1" reqId="req-1" />, {
      wrapper,
    });
    expect(
      await screen.findByRole("link", { name: "Oak Worktop" }),
    ).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Add alternative" }),
    ).toBeNull();
  });
});

describe("comparison rendering", () => {
  beforeEach(() => {
    getMock.mockReset();
    postMock.mockReset();
    patchMock.mockReset();
  });

  it("shows backend 4dp unit price and 2dp line total, unpriced and foreign-currency badges, picker hides columns", async () => {
    mockApi(["project.view", "internal.view", "catalog.write", "prices.view"]);
    render(<ComparisonView projectId="project-1" reqId="req-1" />, { wrapper });
    expect(
      await screen.findByRole("heading", {
        name: "Compare alternatives",
      }),
    ).toBeTruthy();
    // Unit-price row and current-price row both show the converted amount.
    expect(
      screen.getAllByText(/120\.00 EUR inc\. tax/).length,
    ).toBeGreaterThan(0);
    expect(screen.getByText("240.00 EUR")).toBeTruthy();
    expect(screen.getByText("Worktop")).toBeTruthy();
    expect(screen.getAllByText("No price yet").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Another currency/).length).toBeGreaterThan(0);
    const region = screen.getByRole("region", { name: "Comparison table" });
    expect(region.getAttribute("tabindex")).toBe("0");
    expect(screen.getByRole("link", { name: "Pine Worktop" })).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Pine Worktop"));
    await waitFor(() =>
      expect(screen.queryByRole("link", { name: "Pine Worktop" })).toBeNull(),
    );
  });

  it("external member without prices.view sees no fabricated amounts and a role notice", async () => {
    mockApi(["project.view"], { external: true });
    render(<ComparisonView projectId="project-1" reqId="req-1" />, { wrapper });
    expect(
      await screen.findByText(
        "Prices have not been shared with you.",
      ),
    ).toBeTruthy();
    expect(screen.queryByText(/120\.00/)).toBeNull();
    expect(screen.queryByText(/240\.00/)).toBeNull();
    expect(screen.queryByText(/Another currency/)).toBeNull();
  });
});

describe("create alternative while the list is still loading", () => {
  it("shows the new alternative instead of the stale first response", async () => {
    mockApi(["project.view", "catalog.write", "prices.view"]);
    const fallback = getMock.getMockImplementation()!;
    let releaseFirst: (() => void) | undefined;
    let listCalls = 0;
    getMock.mockImplementation((path: string, init?: unknown) => {
      if (path !== "/api/v1/projects/{project_id}/options/")
        return fallback(path, init);
      listCalls += 1;
      if (listCalls > 1)
        return Promise.resolve(ok({ count: 1, results: [baseOption] }));
      return new Promise((resolve) => {
        releaseFirst = () => resolve(ok({ count: 0, results: [] }));
      });
    });
    postMock.mockResolvedValue(ok(baseOption));

    render(
      <RequirementOptionsSection projectId="project-1" reqId="req-1" />,
      { wrapper },
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Add alternative" }),
    );
    fireEvent.change(await screen.findByLabelText("Product name"), {
      target: { value: "Oak Worktop" },
    });
    submitSheet("Add alternative");
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    // Let the mutation's onSuccess run before the first list response lands.
    await new Promise((resolve) => setTimeout(resolve, 50));
    releaseFirst!();

    expect(
      await screen.findByRole("link", { name: "Oak Worktop" }),
    ).toBeTruthy();
  });
});
