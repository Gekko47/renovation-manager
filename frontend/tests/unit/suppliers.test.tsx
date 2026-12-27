import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock, patchMock } = vi.hoisted(() => ({ getMock: vi.fn(), postMock: vi.fn(), patchMock: vi.fn() }));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: patchMock, DELETE: vi.fn() },
  };
});

import { SupplierDetail, SuppliersList, safeHttpUrl } from "@/features/suppliers";
import { branchSchema, supplierSchema } from "@/features/suppliers/schemas";

afterEach(() => cleanup());

beforeAll(() => {
  // jsdom does not implement <dialog> showModal/close; stub the open flag only.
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

const baseSupplier = {
  id: "supplier-1",
  project: "project-1",
  name: "Acme Supplies",
  supplier_type: "retailer",
  website: "https://example.com/acme",
  phone: "0123456789",
  email: "sales@example.com",
  internal_notes: "internal only note",
  archived_at: null,
  archived_by: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const baseBranch = {
  id: "branch-1",
  project: "project-1",
  supplier: "supplier-1",
  name: "Acme Dublin",
  address: "1 Main Street",
  phone: "0198765432",
  email: "dublin@example.com",
  internal_notes: "",
  archived_at: null,
  archived_by: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const product = {
  id: "option-1",
  name: "Blue tile",
  status: "shortlisted",
  requirement: "req-1",
  requirement_name: "Wall tiles",
  room: "room-1",
  room_name: "Bathroom",
  converted_unit_price: "24.9000",
  last_seen_on: "2026-01-09",
  cover_asset_id: null,
};
const products = [
  product,
  {
    ...product,
    id: "option-2",
    name: "Zinc lamp",
    requirement: null,
    requirement_name: null,
    room: null,
    room_name: null,
    converted_unit_price: null,
  },
];

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: pushMock }) }));

let currentSupplier: Record<string, unknown>;

function mockApi(capabilities: string[], supplier: Record<string, unknown> = baseSupplier) {
  currentSupplier = { ...supplier };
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
    if (route.includes("/branches/")) {
      return Promise.resolve(ok({ count: 1, next: null, previous: null, results: [baseBranch] }));
    }
    if (route === "/api/v1/projects/{project_id}/suppliers/{id}/") {
      return Promise.resolve(ok(currentSupplier));
    }
    if (route.endsWith("/suppliers/{supplier_id}/products/")) {
      return Promise.resolve(ok({ count: products.length, next: null, previous: null, results: products }));
    }
    if (route === "/api/v1/projects/{project_id}/supplier-overviews/") {
      const row = { ...currentSupplier, visit_count: 2, last_visited_on: "2026-01-09", product_count: 3 };
      return Promise.resolve(ok({ count: 1, next: null, previous: null, results: [row] }));
    }
    if (route === "/api/v1/projects/{project_id}/suppliers/") {
      return Promise.resolve(ok({ count: 1, next: null, previous: null, results: [currentSupplier] }));
    }
    if (route.includes("/assets/")) {
      return Promise.resolve(ok({ count: 0, next: null, previous: null, results: [] }));
    }
    return Promise.resolve(ok({}));
  });
  postMock.mockImplementation((path: string) => {
    const route = String(path ?? "");
    if (route.includes("/archive/")) {
      currentSupplier = { ...currentSupplier, archived_at: "2026-01-02T00:00:00Z" };
      return Promise.resolve(ok(currentSupplier));
    }
    if (route.includes("/restore/")) {
      currentSupplier = { ...currentSupplier, archived_at: null };
      return Promise.resolve(ok(currentSupplier));
    }
    return Promise.resolve(ok(currentSupplier));
  });
  patchMock.mockResolvedValue(ok(currentSupplier));
}

describe("supplier/branch zod schemas", () => {
  it("name required ≤200, supplier_type enum, phone ≤40", () => {
    const base = { name: "Acme", supplier_type: "retailer" };
    expect(supplierSchema.safeParse(base).success).toBe(true);
    expect(supplierSchema.safeParse({ ...base, name: "" }).success).toBe(false);
    expect(supplierSchema.safeParse({ ...base, name: "x".repeat(201) }).success).toBe(false);
    expect(supplierSchema.safeParse({ ...base, supplier_type: "bogus" }).success).toBe(false);
    expect(supplierSchema.safeParse({ ...base, phone: "x".repeat(41) }).success).toBe(false);
    expect(supplierSchema.safeParse({ ...base, phone: "x".repeat(40) }).success).toBe(true);
  });

  it("website blank-or-http(s) ≤500 and email blank-or-valid", () => {
    const base = { name: "Acme", supplier_type: "other" };
    expect(supplierSchema.safeParse({ ...base, website: "" }).success).toBe(true);
    expect(supplierSchema.safeParse({ ...base, website: "https://example.com" }).success).toBe(true);
    expect(supplierSchema.safeParse({ ...base, website: "http://example.com" }).success).toBe(true);
    expect(supplierSchema.safeParse({ ...base, website: "javascript:alert(1)" }).success).toBe(false);
    expect(supplierSchema.safeParse({ ...base, website: "ftp://example.com" }).success).toBe(false);
    expect(supplierSchema.safeParse({ ...base, website: "not a url" }).success).toBe(false);
    expect(supplierSchema.safeParse({ ...base, website: `https://example.com/${"x".repeat(500)}` }).success).toBe(false);
    expect(supplierSchema.safeParse({ ...base, email: "" }).success).toBe(true);
    expect(supplierSchema.safeParse({ ...base, email: "a@example.com" }).success).toBe(true);
    expect(supplierSchema.safeParse({ ...base, email: "not-an-email" }).success).toBe(false);
  });

  it("branch schema mirrors name/phone/email rules", () => {
    expect(branchSchema.safeParse({ name: "Dublin" }).success).toBe(true);
    expect(branchSchema.safeParse({ name: "" }).success).toBe(false);
    expect(branchSchema.safeParse({ name: "Dublin", email: "bad" }).success).toBe(false);
    expect(branchSchema.safeParse({ name: "Dublin", phone: "x".repeat(41) }).success).toBe(false);
  });
});

describe("safeHttpUrl", () => {
  it("allows only http(s) and rejects script/data schemes", () => {
    // Normalized via URL.href (L4), never the raw input string.
    expect(safeHttpUrl("https://example.com")).toBe("https://example.com/");
    expect(safeHttpUrl("http://example.com")).toBe("http://example.com/");
    expect(safeHttpUrl("HTTPS://Example.COM/Path")).toBe("https://example.com/Path");
    expect(safeHttpUrl("https://example.com/acme")).toBe("https://example.com/acme");
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
    expect(safeHttpUrl("data:text/html,hi")).toBeNull();
    expect(safeHttpUrl("")).toBeNull();
    expect(safeHttpUrl(undefined)).toBeNull();
  });
});

function fetchedPaths(): string[] {
  return getMock.mock.calls.map((call) => String(call[0] ?? ""));
}

describe("suppliers directory capability gating + rendering", () => {
  beforeEach(() => {
    getMock.mockReset();
    postMock.mockReset();
    patchMock.mockReset();
  });

  it("lists stores with what was found there, and adds one from a sheet", async () => {
    mockApi(["project.view", "internal.view", "catalog.write"]);
    render(<SuppliersList projectId="project-1" />, { wrapper });
    const link = await screen.findByRole("link", { name: "Acme Supplies" });
    expect(link.getAttribute("href")).toBe("/projects/project-1/suppliers/supplier-1");
    expect(screen.getByText("Retailer, 3 alternatives, last visit 9 Jan 2026")).toBeTruthy();
    expect(screen.getByLabelText("Search stores")).toBeTruthy();
    expect(screen.getByLabelText("Type")).toBeTruthy();
    expect(screen.getByLabelText("Show archived")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Add store" }));
    const sheet = within(await screen.findByRole("dialog", { name: "Add store" }));
    expect(sheet.getByLabelText("Store name")).toBeTruthy();
    expect(sheet.getByRole("button", { name: "Add store" })).toBeTruthy();
  });

  it("internal.view without catalog.write hides write actions", async () => {
    mockApi(["project.view", "internal.view"]);
    render(<SuppliersList projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("link", { name: "Acme Supplies" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Add store" })).toBeNull();
  });

  it("external member (no internal.view) never sees supplier UI or data", async () => {
    mockApi(["project.view"]);
    render(<SuppliersList projectId="project-1" />, { wrapper });
    expect(await screen.findByText(/only visible to the household/)).toBeTruthy();
    expect(screen.queryByText("Acme Supplies")).toBeNull();
    expect(screen.queryByLabelText("Search stores")).toBeNull();
    expect(screen.queryByRole("button", { name: "Add store" })).toBeNull();
    // L6/M1 regression: no suppliers or assets GET is fired at all.
    const paths = fetchedPaths();
    expect(paths.some((p) => p.includes("/suppliers/"))).toBe(false);
    expect(paths.some((p) => p.includes("/assets/"))).toBe(false);
  });

  it("non-http(s) website is rendered as text, never as href", async () => {
    mockApi(["project.view", "internal.view", "catalog.write"], {
      ...baseSupplier,
      website: "javascript:alert(1)",
    });
    render(<SupplierDetail projectId="project-1" supplierId="supplier-1" />, { wrapper });
    expect(await screen.findByText("javascript:alert(1)")).toBeTruthy();
    const links = screen.queryAllByRole("link");
    expect(links.some((l) => (l.getAttribute("href") ?? "").startsWith("javascript:"))).toBe(false);
  });

  it("create form maps API error envelope details to an alert", async () => {
    mockApi(["project.view", "internal.view", "catalog.write"]);
    postMock.mockImplementation(() =>
      Promise.resolve({
        data: undefined,
        error: {
          error: {
            code: "validation_error",
            message: "Validation failed.",
            details: { name: ["Supplier name already exists in this project."] },
            request_id: "req-1",
          },
        },
        response: { ok: false, status: 400 },
      }),
    );
    render(<SuppliersList projectId="project-1" />, { wrapper });
    fireEvent.click(await screen.findByRole("button", { name: "Add store" }));
    const sheet = within(await screen.findByRole("dialog", { name: "Add store" }));
    fireEvent.change(sheet.getByLabelText("Store name"), { target: { value: "Acme" } });
    fireEvent.click(sheet.getByRole("button", { name: "Add store" }));
    expect(await screen.findByText("Supplier name already exists in this project.")).toBeTruthy();
  });
});

describe("supplier detail capability gating, branches and archive/restore confirmation", () => {
  beforeEach(() => {
    getMock.mockReset();
    postMock.mockReset();
    patchMock.mockReset();
  });

  const openMenu = (name: string) =>
    fireEvent.keyDown(screen.getByRole("button", { name }), { key: "Enter" });

  it("shows contact links, products by room and starts a visit", async () => {
    mockApi(["project.view", "internal.view", "catalog.write"]);
    render(
      <SupplierDetail projectId="project-1" supplierId="supplier-1" visits={<p>visits here</p>} />,
      { wrapper },
    );
    expect(await screen.findByRole("heading", { name: "Acme Supplies" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "0123456789" }).getAttribute("href")).toBe("tel:0123456789");
    expect(screen.getByRole("link", { name: "sales@example.com" }).getAttribute("href")).toBe(
      "mailto:sales@example.com",
    );
    const website = screen.getByRole("link", { name: "https://example.com/acme" });
    expect(website.getAttribute("rel")).toContain("noopener");
    expect(website.getAttribute("rel")).toContain("noreferrer");
    expect(await screen.findByRole("heading", { name: "Bathroom" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "No room" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Blue tile" }).getAttribute("href")).toBe(
      "/projects/project-1/options/option-1",
    );
    expect(screen.getByText("No item yet")).toBeTruthy();
    expect(screen.getByText("visits here")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Start a visit here" }));
    expect(pushMock).toHaveBeenCalledWith("/projects/project-1/visits?supplier=supplier-1");
  });

  it("edits, archives with confirmation and restores", async () => {
    mockApi(["project.view", "internal.view", "catalog.write", "media.upload"]);
    render(<SupplierDetail projectId="project-1" supplierId="supplier-1" />, { wrapper });
    expect(await screen.findByText("internal only note")).toBeTruthy();
    openMenu("Store options");
    fireEvent.click(await screen.findByRole("menuitem", { name: "Edit store" }));
    const sheet = within(await screen.findByRole("dialog", { name: "Edit store" }));
    expect((sheet.getByLabelText("Store name") as HTMLInputElement).value).toBe("Acme Supplies");
    fireEvent.click(sheet.getByRole("button", { name: "Save store" }));
    await waitFor(() => expect(patchMock).toHaveBeenCalled());

    openMenu("Store options");
    fireEvent.click(await screen.findByRole("menuitem", { name: "Archive store" }));
    const dialog = await screen.findByRole("dialog", { name: "Archive this store?" });
    expect(postMock).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Archive store" }));
    fireEvent.click(await screen.findByRole("button", { name: "Restore store" }));
    expect(await screen.findByRole("button", { name: "Start a visit here" })).toBeTruthy();
  });

  it("adds, edits and archives branches", async () => {
    mockApi(["project.view", "internal.view", "catalog.write"]);
    render(<SupplierDetail projectId="project-1" supplierId="supplier-1" />, { wrapper });
    expect(await screen.findByText("Acme Dublin")).toBeTruthy();
    fireEvent.click(screen.getByText("Add branch"));
    const add = within(await screen.findByRole("dialog", { name: "Add branch" }));
    fireEvent.change(add.getByLabelText("Branch name"), { target: { value: "Cork" } });
    fireEvent.click(add.getByRole("button", { name: "Add branch" }));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls[0][1].body).toMatchObject({ name: "Cork" });

    openMenu("Options for Acme Dublin");
    fireEvent.click(await screen.findByRole("menuitem", { name: "Edit branch" }));
    const edit = within(await screen.findByRole("dialog", { name: "Edit branch" }));
    expect((edit.getByLabelText("Branch name") as HTMLInputElement).value).toBe("Acme Dublin");
    fireEvent.click(edit.getByRole("button", { name: "Close" }));

    openMenu("Options for Acme Dublin");
    fireEvent.click(await screen.findByRole("menuitem", { name: "Archive branch" }));
    expect(await screen.findByRole("dialog", { name: "Archive this branch?" })).toBeTruthy();
  });

  it("without catalog.write there are no write actions", async () => {
    mockApi(["project.view", "internal.view"]);
    render(<SupplierDetail projectId="project-1" supplierId="supplier-1" />, { wrapper });
    expect(await screen.findByText("Acme Dublin")).toBeTruthy();
    for (const name of ["Start a visit here", "Store options", "Options for Acme Dublin"]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
    expect(screen.queryByText("Add branch")).toBeNull();
  });

  it("external member never sees supplier detail data", async () => {
    mockApi(["project.view"]);
    render(<SupplierDetail projectId="project-1" supplierId="supplier-1" />, { wrapper });
    expect(await screen.findByText(/only visible to the household/)).toBeTruthy();
    expect(screen.queryByText("Acme Supplies")).toBeNull();
    expect(screen.queryByText("internal only note")).toBeNull();
    expect(screen.queryByText("Acme Dublin")).toBeNull();
    // L6/M1 regression: detail, branches and assets queries are all disabled
    // without internal.view — the assets query must not fire (M1).
    const paths = fetchedPaths();
    expect(paths.some((p) => p.includes("/suppliers/"))).toBe(false);
    expect(paths.some((p) => p.includes("/assets/"))).toBe(false);
  });
});
