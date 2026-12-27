import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const { getMock } = vi.hoisted(() => ({ getMock: vi.fn() }));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() },
  };
});

import { FilesLibrary } from "@/features/media";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

describe("Phase 13 unassigned files toggle", () => {
  it("adds unassigned=true to the assets query when toggled", async () => {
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
              role: "owner",
              capabilities: ["project.view", "internal.view", "media.upload"],
            },
          }),
        );
      }
      return Promise.resolve(ok({ count: 0, next: null, previous: null, results: [] }));
    });
    render(<FilesLibrary projectId="project-1" />, { wrapper });
    expect(await screen.findByRole("heading", { name: "Files" })).toBeTruthy();
    const toggle = (await screen.findByLabelText("Not used anywhere yet")) as HTMLInputElement;
    expect(toggle.checked).toBe(false);
    fireEvent.click(toggle);
    expect(toggle.checked).toBe(true);
    await waitFor(() => {
      const assetCalls = getMock.mock.calls.filter(
        (call) => String(call[0]) === "/api/v1/projects/{project_id}/assets/",
      );
      expect(
        assetCalls.some(
          (call) =>
            (call[1] as { params?: { query?: { unassigned?: boolean } } } | undefined)?.params
              ?.query?.unassigned === true,
        ),
      ).toBe(true);
    });
  });
});
