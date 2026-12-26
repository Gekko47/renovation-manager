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

  it("internal.view + catalog.write sees search, filter, archived toggle and create form", async () => {
    mockApi(["project.view", "internal.view", "catalog.write"]);
    render(<SuppliersList projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("link", { name: "Acme Supplies" })).toBeTruthy();
    expect(screen.getByLabelText("Search suppliers")).toBeTruthy();
    expect(screen.getByLabelText("Supplier type filter")).toBeTruthy();
    expect(screen.getByLabelText(/Show archived suppliers/)).toBeTruthy();
    const website = screen.getByRole("link", { name: "https://example.com/acme" });
    expect(website.getAttribute("href")).toBe("https://example.com/acme");
    expect(website.getAttribute("rel")).toContain("noopener");
    expect(website.getAttribute("rel")).toContain("noreferrer");
    fireEvent.click(screen.getByRole("button", { name: "Add store" }));
    expect(await screen.findByLabelText("Supplier name")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Create supplier" })).toBeTruthy();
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
    expect(await screen.findByText(/only visible to internal/)).toBeTruthy();
    expect(screen.queryByText("Acme Supplies")).toBeNull();
    expect(screen.queryByLabelText("Search suppliers")).toBeNull();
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
    render(<SuppliersList projectId="project-1" />, { wrapper });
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
    expect(await screen.findByLabelText("Supplier name")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Supplier name"), { target: { value: "Acme" } });
    fireEvent.click(screen.getByRole("button", { name: "Create supplier" }));
    expect(await screen.findByText("Supplier name already exists in this project.")).toBeTruthy();
  });
});

describe("supplier detail capability gating, branches and archive/restore confirmation", () => {
  beforeEach(() => {
    getMock.mockReset();
    postMock.mockReset();
    patchMock.mockReset();
  });

  it("catalog.write sees edit, branch create/edit/archive and supplier archive with confirmation", async () => {
    mockApi(["project.view", "internal.view", "catalog.write", "media.upload"]);
    render(<SupplierDetail projectId="project-1" supplierId="supplier-1" />, { wrapper });
    expect(await screen.findByText("Acme Dublin")).toBeTruthy();
    expect(screen.getByText("internal only note")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Create branch" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Edit branch" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Archive branch" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Save supplier" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Archive supplier" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("Archive this supplier?");
    fireEvent.click(within(dialog).getByRole("button", { name: "Archive supplier" }));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(await screen.findByRole("button", { name: "Restore supplier" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Restore supplier" }));
    const restoreDialog = await screen.findByRole("dialog");
    expect(restoreDialog.textContent).toContain("Restore this supplier?");
    fireEvent.click(within(restoreDialog).getByRole("button", { name: "Restore supplier" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Archive supplier" })).toBeTruthy());
  });

  it("without catalog.write no write actions on detail or branches", async () => {
    mockApi(["project.view", "internal.view"]);
    render(<SupplierDetail projectId="project-1" supplierId="supplier-1" />, { wrapper });
    expect(await screen.findByText("Acme Dublin")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Archive supplier" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Create branch" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Edit branch" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Save supplier" })).toBeNull();
  });

  it("external member never sees supplier detail data", async () => {
    mockApi(["project.view"]);
    render(<SupplierDetail projectId="project-1" supplierId="supplier-1" />, { wrapper });
    expect(await screen.findByText(/only visible to internal/)).toBeTruthy();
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
