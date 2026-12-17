import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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
  buildImportSuggestions,
  IMPORT_ERROR_MESSAGES,
  IMPORT_POLL_INTERVAL_MS,
  importErrorMessage,
  importUrlSchema,
  parseImportResult,
  URL_IMPORT_DISABLED_MESSAGE,
  type ImportSuggestionResult,
} from "@/features/imports";
import { OptionForm, type ProductOption } from "@/features/products";

afterEach(() => cleanup());

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function ok(data: unknown, status = 200) {
  return { data, error: undefined, response: { ok: true, status } };
}

function fail(status: number, code: string, message: string) {
  return {
    data: undefined,
    error: { error: { code, message, details: {}, request_id: "req-1" } },
    response: { ok: false, status },
  };
}

const baseOption: ProductOption = {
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
  preferred_offer: null,
  archived_at: null,
  archived_by: null,
  allowed_transitions: ["shortlisted", "rejected"],
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function projectWith(capabilities: string[], role = "owner") {
  return {
    id: "project-1",
    name: "House",
    status: "active",
    currency: "EUR",
    price_basis: "inclusive",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    my_membership: { id: "m1", role, capabilities },
  };
}

const pendingJob = {
  id: "job-1",
  project: "project-1",
  requested_by: "user-1",
  url: "https://example.com/tap",
  status: "pending",
  result: {},
  error_code: "",
  completed_at: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const runningJob = { ...pendingJob, status: "running" };

const succeededResult = {
  schema_version: 1,
  title: "Page title",
  og: {
    title: "OG tap",
    description: "A brushed mixer tap.",
    image_url: "https://cdn.example.com/tap.jpg",
  },
  product: {
    name: "Brushed Tap",
    brand: "Brushed Brand",
    sku: "TAP-1",
    gtin: "5901234123457",
    price: "129.9900",
    price_currency: "USD",
  },
};

const succeededJob = {
  ...pendingJob,
  status: "succeeded",
  result: succeededResult,
  completed_at: "2026-01-01T00:00:10Z",
};

function mockProject(capabilities: string[], role = "owner") {
  getMock.mockImplementation((path: string) => {
    if (String(path) === "/api/v1/projects/{id}/") {
      return Promise.resolve(ok(projectWith(capabilities, role)));
    }
    return Promise.resolve(ok({}));
  });
}

async function submitImportUrl() {
  fireEvent.change(screen.getByLabelText("Product page URL for import"), {
    target: { value: "https://example.com/tap" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Import from URL" }));
}

describe("import URL schema and result parsing", () => {
  it("validates http(s) URLs, length and blank input", () => {
    expect(importUrlSchema.safeParse({ url: "https://example.com/tap" }).success).toBe(true);
    expect(importUrlSchema.safeParse({ url: "http://example.com/tap" }).success).toBe(true);
    expect(importUrlSchema.safeParse({ url: "" }).success).toBe(false);
    expect(importUrlSchema.safeParse({ url: "ftp://example.com/file" }).success).toBe(false);
    expect(importUrlSchema.safeParse({ url: "javascript:alert(1)" }).success).toBe(false);
    expect(importUrlSchema.safeParse({ url: `https://example.com/${"x".repeat(2049)}` }).success).toBe(false);
  });

  it("parses suggestion results defensively and keeps prices as strings", () => {
    expect(parseImportResult(null)).toBeNull();
    expect(parseImportResult("text")).toBeNull();
    expect(parseImportResult([])).toBeNull();
    expect(parseImportResult(succeededResult)).toEqual(succeededResult);

    const partial = parseImportResult({
      title: "Page",
      og: { description: "Only description" },
      product: { name: "Tap", price: 129.99, price_currency: 12 },
    });
    expect(partial).not.toBeNull();
    expect(partial?.og.image_url).toBe("");
    expect(partial?.product.brand).toBe("");
    expect(partial?.product.price).toBe("");
    expect(partial?.product.price_currency).toBe("");
  });

  it("maps every closed error_code to a friendly message and falls back safely", () => {
    const codes = [
      "invalid_url",
      "blocked_address",
      "dns_failure",
      "connect_failure",
      "tls_failure",
      "timeout",
      "too_large",
      "unsupported_content_type",
      "unsupported_encoding",
      "http_status",
      "too_many_redirects",
      "redirect_downgrade",
      "invalid_response",
      "feature_disabled",
      "forbidden",
    ];
    expect(Object.keys(IMPORT_ERROR_MESSAGES).sort()).toEqual([...codes].sort());
    for (const code of codes) {
      const message = importErrorMessage(code);
      expect(message.length).toBeGreaterThan(0);
      expect(message).not.toBe(code);
    }
    expect(importErrorMessage("blocked_address")).toMatch(/not allowed/i);
    expect(importErrorMessage("feature_disabled")).toBe(URL_IMPORT_DISABLED_MESSAGE);
    expect(importErrorMessage("unknown_code")).toBe("The page could not be imported.");
    expect(importErrorMessage("")).toBe("The page could not be imported.");
  });

  it("builds field suggestions with name fallbacks and display-only price text", () => {
    const result: ImportSuggestionResult = {
      schema_version: 1,
      title: "Page title",
      og: { title: "", description: "", image_url: "https://cdn.example.com/x.jpg" },
      product: {
        name: "",
        brand: "Maker",
        sku: "",
        gtin: "",
        price: "0129.9900",
        price_currency: "USD",
      },
    };
    const suggestions = buildImportSuggestions(result);
    expect(suggestions.fields).toEqual([
      { field: "name", label: "Alternative name", value: "Page title" },
      { field: "manufacturer", label: "Manufacturer", value: "Maker" },
    ]);
    expect(suggestions.price).toEqual({ amount: "0129.9900", currency: "USD" });
    expect(suggestions.imageUrl).toBe("https://cdn.example.com/x.jpg");

    const ogFallback = buildImportSuggestions({
      ...result,
      product: { ...result.product, brand: "" },
    });
    expect(ogFallback.fields[0]).toEqual({ field: "name", label: "Alternative name", value: "Page title" });
  });
});

describe("Import from URL panel integration", () => {
  beforeEach(() => {
    getMock.mockReset();
    postMock.mockReset();
    patchMock.mockReset();
  });

  it("is hidden without catalog.write and fires no import requests", async () => {
    mockProject(["project.view"], "builder");
    render(<OptionForm projectId="project-1" />, { wrapper });
    await waitFor(() => expect(getMock).toHaveBeenCalled());
    expect(screen.queryByRole("heading", { name: "Import from URL" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Import from URL" })).toBeNull();
    expect(getMock.mock.calls.some((call) => String(call[0]).includes("/imports/"))).toBe(false);
    expect(postMock).not.toHaveBeenCalled();
  });

  it("validates the URL client-side before POSTing", async () => {
    mockProject(["project.view", "internal.view", "catalog.write", "prices.view"]);
    render(<OptionForm projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Import from URL" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Product page URL for import"), {
      target: { value: "not a url" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Import from URL" }));
    expect(await screen.findByText("Enter a valid http(s) URL.")).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
  });

  it("polls pending → running → succeeded, shows per-field Use this, and never auto-saves or auto-overwrites", async () => {
    const project = projectWith(["project.view", "internal.view", "catalog.write", "prices.view"]);
    let resolveRunning: ((value: unknown) => void) | undefined;
    const runningDeferred = new Promise((resolve) => {
      resolveRunning = resolve;
    });
    let detailCalls = 0;
    getMock.mockImplementation((path: string) => {
      const route = String(path);
      if (route === "/api/v1/projects/{id}/") return Promise.resolve(ok(project));
      if (route === "/api/v1/projects/{project_id}/imports/{id}/") {
        detailCalls += 1;
        if (detailCalls === 1) return runningDeferred;
        return Promise.resolve(ok(succeededJob));
      }
      return Promise.resolve(ok({}));
    });
    postMock.mockImplementation((path: string) => {
      if (String(path).endsWith("/imports/")) return Promise.resolve(ok(pendingJob, 202));
      return Promise.resolve(ok({}));
    });

    render(<OptionForm projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Import from URL" })).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Alternative name"), { target: { value: "Typed Name" } });
    fireEvent.change(screen.getByLabelText("Manufacturer (optional)"), { target: { value: "Typed Maker" } });
    fireEvent.change(screen.getByLabelText("SKU (optional)"), { target: { value: "TYPED-SKU" } });
    await submitImportUrl();

    expect(await screen.findByText("Waiting to import…")).toBeTruthy();
    resolveRunning?.(ok(runningJob));
    expect(await screen.findByText("Importing page…")).toBeTruthy();
    expect(
      await screen.findByRole("button", { name: "Use this for Manufacturer" }, { timeout: 5000 }),
    ).toBeTruthy();
    expect(detailCalls).toBeGreaterThanOrEqual(2);

    // Entered fields stay untouched after suggestions arrive.
    expect((screen.getByLabelText("Alternative name") as HTMLInputElement).value).toBe("Typed Name");
    expect((screen.getByLabelText("Manufacturer (optional)") as HTMLInputElement).value).toBe("Typed Maker");
    expect((screen.getByLabelText("SKU (optional)") as HTMLInputElement).value).toBe("TYPED-SKU");
    expect(postMock.mock.calls.some((call) => String(call[0]).endsWith("/options/"))).toBe(false);
    expect(patchMock).not.toHaveBeenCalled();

    // Price is shown as plain text (no float formatting) with no Use this action.
    expect(screen.getByText(/129\.9900 USD/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Suggested price/i })).toBeNull();

    // Using one suggestion fills only that field.
    fireEvent.click(screen.getByRole("button", { name: "Use this for Barcode" }));
    expect((screen.getByLabelText("Barcode (optional)") as HTMLInputElement).value).toBe("5901234123457");
    expect((screen.getByLabelText("Alternative name") as HTMLInputElement).value).toBe("Typed Name");
    expect((screen.getByLabelText("Manufacturer (optional)") as HTMLInputElement).value).toBe("Typed Maker");
    expect((screen.getByLabelText("SKU (optional)") as HTMLInputElement).value).toBe("TYPED-SKU");
    expect(screen.getByRole("status").textContent).toContain("Filled Barcode");
    expect(postMock.mock.calls.some((call) => String(call[0]).endsWith("/options/"))).toBe(false);
    expect(patchMock).not.toHaveBeenCalled();
  });

  it("edit form: Use this only pre-fills the local field; saving still sends the existing PATCH", async () => {
    mockProject(["project.view", "internal.view", "catalog.write", "prices.view"]);
    getMock.mockImplementation((path: string) => {
      const route = String(path);
      if (route === "/api/v1/projects/{id}/") {
        return Promise.resolve(ok(projectWith(["project.view", "internal.view", "catalog.write", "prices.view"])));
      }
      if (route === "/api/v1/projects/{project_id}/imports/{id}/") {
        return Promise.resolve(ok(succeededJob));
      }
      return Promise.resolve(ok({}));
    });
    postMock.mockImplementation((path: string) => {
      if (String(path).endsWith("/imports/")) return Promise.resolve(ok(pendingJob, 202));
      return Promise.resolve(ok({}));
    });
    patchMock.mockResolvedValue(ok({ ...baseOption, manufacturer: "Brushed Brand" }));

    render(<OptionForm projectId="project-1" initial={baseOption} />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Import from URL" })).toBeTruthy();
    expect((screen.getByLabelText("Alternative name") as HTMLInputElement).value).toBe("Oak Worktop");
    expect((screen.getByLabelText("Manufacturer (optional)") as HTMLInputElement).value).toBe("Acme Timber");

    await submitImportUrl();
    expect(
      await screen.findByRole("button", { name: "Use this for Manufacturer" }, { timeout: 5000 }),
    ).toBeTruthy();
    expect((screen.getByLabelText("Alternative name") as HTMLInputElement).value).toBe("Oak Worktop");
    expect((screen.getByLabelText("Manufacturer (optional)") as HTMLInputElement).value).toBe("Acme Timber");
    expect((screen.getByLabelText("SKU (optional)") as HTMLInputElement).value).toBe("SKU-1");
    expect(patchMock).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Use this for Manufacturer" }));
    expect((screen.getByLabelText("Manufacturer (optional)") as HTMLInputElement).value).toBe("Brushed Brand");
    expect((screen.getByLabelText("Alternative name") as HTMLInputElement).value).toBe("Oak Worktop");
    expect((screen.getByLabelText("SKU (optional)") as HTMLInputElement).value).toBe("SKU-1");
    expect(patchMock).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Save alternative" }));
    await waitFor(() => expect(patchMock).toHaveBeenCalledTimes(1));
    const [path, init] = patchMock.mock.calls[0] as [string, { body: Record<string, unknown> }];
    expect(path).toBe("/api/v1/projects/{project_id}/options/{id}/");
    expect(init.body.name).toBe("Oak Worktop");
    expect(init.body.manufacturer).toBe("Brushed Brand");
    expect(init.body.sku).toBe("SKU-1");
  });

  it("shows a friendly message mapped from a failed job error_code", async () => {
    mockProject(["project.view", "internal.view", "catalog.write", "prices.view"]);
    getMock.mockImplementation((path: string) => {
      const route = String(path);
      if (route === "/api/v1/projects/{id}/") {
        return Promise.resolve(ok(projectWith(["project.view", "internal.view", "catalog.write", "prices.view"])));
      }
      if (route === "/api/v1/projects/{project_id}/imports/{id}/") {
        return Promise.resolve(
          ok({ ...pendingJob, status: "failed", error_code: "blocked_address", result: {} }),
        );
      }
      return Promise.resolve(ok({}));
    });
    postMock.mockResolvedValue(ok(pendingJob, 202));

    render(<OptionForm projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Import from URL" })).toBeTruthy();
    await submitImportUrl();
    expect(
      await screen.findByText(IMPORT_ERROR_MESSAGES.blocked_address, {}, { timeout: 5000 }),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Use this/i })).toBeNull();
    expect(postMock.mock.calls.some((call) => String(call[0]).endsWith("/options/"))).toBe(false);
  });

  it("stops polling after a poll error even while previous pending data is cached", async () => {
    mockProject(["project.view", "internal.view", "catalog.write", "prices.view"]);
    let detailCalls = 0;
    getMock.mockImplementation((path: string) => {
      const route = String(path);
      if (route === "/api/v1/projects/{id}/") {
        return Promise.resolve(ok(projectWith(["project.view", "internal.view", "catalog.write", "prices.view"])));
      }
      if (route === "/api/v1/projects/{project_id}/imports/{id}/") {
        detailCalls += 1;
        // First poll succeeds while running; the next poll fails feature-off (404).
        if (detailCalls === 1) return Promise.resolve(ok(runningJob));
        return Promise.resolve(fail(404, "not_found", "Not found."));
      }
      return Promise.resolve(ok({}));
    });
    postMock.mockResolvedValue(ok(pendingJob, 202));

    render(<OptionForm projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Import from URL" })).toBeTruthy();
    await submitImportUrl();

    expect(await screen.findByText(URL_IMPORT_DISABLED_MESSAGE, {}, { timeout: 5000 })).toBeTruthy();
    expect(detailCalls).toBe(2);
    expect(screen.queryByText("Importing page…")).toBeNull();

    // Wait beyond one poll interval: the cached running job must not restart polling.
    await new Promise((resolve) => setTimeout(resolve, IMPORT_POLL_INTERVAL_MS + 500));
    expect(detailCalls).toBe(2);
    expect(screen.queryByText("Importing page…")).toBeNull();
    expect(screen.queryByText("Waiting to import…")).toBeNull();
  }, 15000);

  it("treats a 404 from POST as URL import not enabled without crashing", async () => {
    mockProject(["project.view", "internal.view", "catalog.write", "prices.view"]);
    postMock.mockResolvedValue(fail(404, "not_found", "Not found."));

    render(<OptionForm projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Import from URL" })).toBeTruthy();
    await submitImportUrl();
    expect(await screen.findByText(URL_IMPORT_DISABLED_MESSAGE)).toBeTruthy();
    expect(screen.getByLabelText("Alternative name")).toBeTruthy();
    expect(getMock.mock.calls.some((call) => String(call[0]).includes("/imports/"))).toBe(false);
  });

  it("shows the friendly throttle message on a 429 POST response", async () => {
    mockProject(["project.view", "internal.view", "catalog.write", "prices.view"]);
    postMock.mockResolvedValue(fail(429, "throttled", "Too many attempts."));

    render(<OptionForm projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Import from URL" })).toBeTruthy();
    await submitImportUrl();
    expect(await screen.findByText("Too many attempts. Please try again later.")).toBeTruthy();
    expect(screen.getByLabelText("Alternative name")).toBeTruthy();
  });
});
