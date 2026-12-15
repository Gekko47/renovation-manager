import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: vi.fn(), DELETE: vi.fn() },
  };
});

import { SchedulesPage } from "@/features/schedules";
import { issueRevisionSchema } from "@/features/schedules/schemas";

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

const revision = {
  id: "rev-1",
  project: "project-1",
  number: 1,
  title: "First issue",
  scope_filter: {},
  include_prices: true,
  shared_with_external: false,
  status: "ready",
  generation_error: "",
  issued_by: "user-1",
  issued_by_name: "Owner",
  issued_at: "2026-01-02T00:00:00Z",
  pdf_asset: "asset-pdf",
  csv_asset: "asset-csv",
  created_at: "2026-01-02T00:00:00Z",
  updated_at: "2026-01-02T00:00:00Z",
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
    if (route.includes("schedule-revisions")) {
      return Promise.resolve(
        ok({ count: 1, next: null, previous: null, results: [revision] }),
      );
    }
    return Promise.resolve(
      ok({ count: 0, next: null, previous: null, results: [] }),
    );
  });
}

describe("issueRevisionSchema", () => {
  it("requires a title", () => {
    expect(
      issueRevisionSchema.safeParse({
        title: "",
        include_prices: false,
        shared_with_external: false,
      }).success,
    ).toBe(false);
    expect(
      issueRevisionSchema.safeParse({
        title: "Rev 1",
        include_prices: true,
        shared_with_external: false,
      }).success,
    ).toBe(true);
  });
});

describe("SchedulesPage", () => {
  it("renders revisions, downloads and report links for internal members", async () => {
    mockApi(["schedules.view", "schedules.issue", "reports.export"]);
    render(<SchedulesPage projectId="project-1" />, { wrapper });
    expect(await screen.findByText(/Revision 1: First issue/)).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "Download PDF" }).getAttribute("href"),
    ).toContain("/schedule-revisions/rev-1/pdf/");
    expect(screen.getByRole("link", { name: "Download CSV" })).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "Budget summary CSV" }),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "Issue revision" })).toBeTruthy();
  });

  it("builder sees shared revisions read-only without issue form or reports", async () => {
    mockApi(["schedules.view"]);
    render(<SchedulesPage projectId="project-1" />, { wrapper });
    expect(await screen.findByText(/Revision 1: First issue/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Issue revision" })).toBeNull();
    expect(
      screen.queryByRole("link", { name: "Budget summary CSV" }),
    ).toBeNull();
  });

  it("fires NO revisions query without schedules.view", async () => {
    mockApi(["project.view"]);
    getMock.mockClear();
    render(<SchedulesPage projectId="project-1" />, { wrapper });
    expect(await screen.findByText(/do not have permission/i)).toBeTruthy();
    const calls = getMock.mock.calls.filter((c) =>
      String(c[0]).includes("schedule-revisions"),
    );
    expect(calls).toHaveLength(0);
  });
});
