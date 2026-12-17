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

vi.mock("next/navigation", () => ({
  usePathname: () => "/projects/project-1",
}));

import {
  AuditEventList,
  ProjectNav,
  ProjectSettingsForm,
  type ProjectDetail,
} from "@/features/projects";

afterEach(() => cleanup());

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function makeProject(capabilities: string[]): ProjectDetail {
  return {
    id: "project-1",
    name: "Kitchen renovation",
    status: "active",
    created_by: "user-1",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    my_membership: {
      id: "member-1",
      role: capabilities.includes("audit.view") ? "owner" : "builder",
      capabilities,
    },
  } as unknown as ProjectDetail;
}

describe("capability gating", () => {
  beforeEach(() => {
    getMock.mockReset();
    getMock.mockResolvedValue({
      data: { count: 0, next: null, previous: null, results: [] },
      error: undefined,
      response: { ok: true, status: 200 },
    });
  });

  it("owner nav shows Settings and Audit log links", () => {
    render(
      <ProjectNav
        project={makeProject([
          "project.view",
          "project.manage",
          "members.manage",
          "audit.view",
          "catalog.write",
        ])}
      />,
    );
    fireEvent.click(screen.getByText("Project tools"));
    expect(screen.getByRole("link", { name: "Settings" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Audit log" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Members" })).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "Capture a product" }),
    ).toBeTruthy();
  });

  it("builder nav hides Settings and Audit log links", () => {
    render(<ProjectNav project={makeProject(["project.view"])} />);
    fireEvent.click(screen.getByText("Project tools"));
    expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Audit log" })).toBeNull();
    // ADR 0025: external members get no Members link.
    expect(screen.queryByRole("link", { name: "Members" })).toBeNull();
    // Phase 13: Capture is gated on catalog.write.
    expect(
      screen.queryByRole("link", { name: "Capture a product" }),
    ).toBeNull();
    expect(screen.getByRole("link", { name: "Project overview" })).toBeTruthy();
  });

  it("builder nav shows Approved selections and hides internal links (ADR 0025)", () => {
    render(
      <ProjectNav project={makeProject(["project.view", "schedules.view"])} />,
    );
    fireEvent.click(screen.getByText("Project tools"));
    expect(
      screen.getByRole("link", { name: "Approved selections" }),
    ).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Renovation items" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Suppliers" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Store visits" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Orders" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Budget" })).toBeNull();
    expect(screen.getByRole("link", { name: "Schedules" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Files" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Rooms" })).toBeTruthy();
  });

  it("builder nav shows Orders and Budget only with the matching capabilities", () => {
    render(
      <ProjectNav
        project={makeProject(["project.view", "orders.view", "budget.view"])}
      />,
    );
    fireEvent.click(screen.getByText("Project tools"));
    expect(screen.getByRole("link", { name: "Orders" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Budget" })).toBeTruthy();
  });

  it("owner nav labels requirements as Renovation items", () => {
    render(
      <ProjectNav
        project={makeProject([
          "project.view",
          "project.manage",
          "members.manage",
          "audit.view",
        ])}
      />,
    );
    fireEvent.click(screen.getByText("Project tools"));
    expect(screen.getByRole("link", { name: "Renovation items" })).toBeTruthy();
    expect(
      screen.queryByRole("link", { name: "Approved selections" }),
    ).toBeNull();
  });

  it("settings form is forbidden without project.manage", () => {
    render(<ProjectSettingsForm project={makeProject(["project.view"])} />, {
      wrapper,
    });
    expect(screen.getByText(/403 — Access denied/)).toBeTruthy();
    expect(screen.queryByLabelText("Project name")).toBeNull();
  });

  it("settings form renders for project.manage", () => {
    render(
      <ProjectSettingsForm
        project={makeProject(["project.view", "project.manage"])}
      />,
      { wrapper },
    );
    expect(screen.getByLabelText("Project name")).toBeTruthy();
  });

  it("audit list shows forbidden state without audit.view", () => {
    render(<AuditEventList project={makeProject(["project.view"])} />, {
      wrapper,
    });
    expect(screen.getByText(/403 — Access denied/)).toBeTruthy();
  });

  it("audit list shows empty state when there are no events", async () => {
    render(
      <AuditEventList project={makeProject(["project.view", "audit.view"])} />,
      { wrapper },
    );
    expect(await screen.findByText("No audit events yet.")).toBeTruthy();
  });
});
