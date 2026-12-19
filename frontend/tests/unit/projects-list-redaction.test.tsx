import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock } = vi.hoisted(() => ({ getMock: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/projects",
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: vi.fn(), PATCH: vi.fn() },
  };
});

import { ProjectsList } from "@/features/projects";

afterEach(() => cleanup());

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function mockList(results: unknown[]) {
  getMock.mockResolvedValue({
    data: { count: results.length, next: null, previous: null, results },
    error: undefined,
    response: { ok: true, status: 200 },
  });
}

// S05 (frontend regression): the backend redacts `default_tax_rate` and
// `created_by` from project-list payloads for external (builder/viewer) and
// unresolved members — covered backend-side by
// test_s05_project_list_redacts_external in
// backend/tests/security/test_s05_response_redaction.py. The list UI must
// additionally never surface those fields, even if a payload contains them:
// ProjectsList renders only name, status, currency, price-basis label and
// description (the list payload carries no role/my_membership).
describe("ProjectsList S05 redaction", () => {
  beforeEach(() => {
    getMock.mockReset();
  });

  it("renders an external (builder/viewer) payload that omits tax rate and created_by", async () => {
    // Mirrors the redacted API response: no default_tax_rate, no created_by.
    mockList([
      {
        id: "11111111-1111-1111-1111-111111111111",
        name: "External view project",
        description: "Shared with builders",
        address: "1 Example Street",
        currency: "EUR",
        price_basis: "inclusive",
        timezone: "Europe/Dublin",
        status: "active",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);

    const { container } = render(<ProjectsList />, { wrapper });

    expect(await screen.findByText("External view project")).toBeTruthy();
    expect(screen.getByText("Shared with builders")).toBeTruthy();
    expect(screen.getByText("EUR")).toBeTruthy();
    expect(screen.getByText("active")).toBeTruthy();
    expect(screen.getByText("inc. tax")).toBeTruthy();

    const text = container.textContent ?? "";
    expect(text).not.toContain("default_tax_rate");
    expect(text).not.toContain("created_by");
    expect(screen.queryByText(/default_tax_rate|created_by/)).toBeNull();
  });

  it("never surfaces tax rate or created_by even when a payload contains them", async () => {
    // Owner-shaped payload carrying sentinel values: if the list ever started
    // rendering these fields, the sentinels would appear in the text.
    const taxRateSentinel = "0.23";
    const createdBySentinel = "22222222-2222-2222-2222-222222222222";
    mockList([
      {
        id: "33333333-3333-3333-3333-333333333333",
        name: "Owner view project",
        description: "Full payload",
        currency: "EUR",
        price_basis: "exclusive",
        default_tax_rate: taxRateSentinel,
        timezone: "Europe/Dublin",
        status: "active",
        created_by: createdBySentinel,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);

    const { container } = render(<ProjectsList />, { wrapper });

    expect(await screen.findByText("Owner view project")).toBeTruthy();
    expect(screen.getByText("Full payload")).toBeTruthy();
    expect(screen.getByText("ex. tax")).toBeTruthy();

    const text = container.textContent ?? "";
    expect(text).not.toContain(taxRateSentinel);
    expect(text).not.toContain(createdBySentinel);
    expect(text).not.toContain("default_tax_rate");
    expect(text).not.toContain("created_by");
    expect(screen.queryByText(taxRateSentinel)).toBeNull();
    expect(screen.queryByText(createdBySentinel)).toBeNull();
  });
});
