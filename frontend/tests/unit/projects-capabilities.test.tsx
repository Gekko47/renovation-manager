import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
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
  usePathname: () => "/projects/project-1/settings",
}));

import ProjectSettingsPage from "@/app/(app)/projects/[id]/settings/page";
import { buildAddMenuItems, buildNavGroups } from "@/features/navigation";
import {
  AuditEventList,
  getMyMembership,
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

  function navLabels(capabilities: string[]) {
    const project = makeProject(capabilities);
    const groups = buildNavGroups({
      membership: getMyMembership(project),
      projectId: project.id,
      pathname: `/projects/${project.id}/rooms`,
    });
    return groups.flatMap((group) => group.items.map((item) => item.resolvedLabel));
  }

  it("owner nav shows Settings, Audit log, Members and Stores/Store visits", () => {
    const labels = navLabels([
      "project.view",
      "project.manage",
      "members.manage",
      "audit.view",
      "catalog.write",
      "internal.view",
    ]);
    expect(labels).toContain("Settings");
    expect(labels).toContain("Audit log");
    expect(labels).toContain("Members");
    expect(labels).toContain("Stores");
    expect(labels).toContain("Store visits");
    expect(labels).toContain("Renovation items");
    expect(labels).not.toContain("Approved selections");
  });

  it("builder nav hides Settings, Audit log, Members and internal links", () => {
    const labels = navLabels(["project.view", "schedules.view"]);
    expect(labels).not.toContain("Settings");
    expect(labels).not.toContain("Audit log");
    expect(labels).not.toContain("Members");
    expect(labels).not.toContain("Stores");
    expect(labels).not.toContain("Store visits");
    expect(labels).toContain("Overview");
    expect(labels).toContain("Rooms");
  });

  it("builder nav shows Approved selections and keeps Schedules/Files/Rooms (ADR 0025)", () => {
    const labels = navLabels(["project.view", "schedules.view"]);
    expect(labels).toContain("Approved selections");
    expect(labels).not.toContain("Renovation items");
    expect(labels).not.toContain("Stores");
    expect(labels).not.toContain("Store visits");
    expect(labels).not.toContain("Orders");
    expect(labels).not.toContain("Budget");
    expect(labels).toContain("Schedules");
    expect(labels).toContain("Files");
    expect(labels).toContain("Rooms");
  });

  it("builder nav shows Orders and Budget only with the matching capabilities", () => {
    const labels = navLabels([
      "project.view",
      "orders.view",
      "budget.view",
    ]);
    expect(labels).toContain("Orders");
    expect(labels).toContain("Budget");
  });

  it("external members get no add-menu actions", () => {
    expect(
      buildAddMenuItems({
        role: "builder",
        capabilities: ["project.view", "schedules.view"],
      }),
    ).toEqual([]);
    expect(
      buildAddMenuItems({
        role: "viewer",
        capabilities: ["project.view"],
      }),
    ).toEqual([]);
  });

  it("internal catalog writers get capability-filtered add actions", () => {
    const owner = buildAddMenuItems({
      role: "owner",
      capabilities: [
        "catalog.write",
        "internal.view",
        "media.upload",
      ],
    });
    expect(owner.map((item) => item.label)).toEqual([
      "Store visit",
      "Product",
      "Renovation item",
      "Room",
      "Store",
    ]);
    const editorWithoutInternal = buildAddMenuItems({
      role: "editor",
      capabilities: ["catalog.write"],
    });
    expect(editorWithoutInternal.map((item) => item.label)).toEqual([
      "Product",
      "Renovation item",
      "Room",
    ]);
  });

  it("settings page is forbidden without project.manage", async () => {
    getMock.mockImplementation((path: string) =>
      Promise.resolve({
        data:
          path === "/api/v1/projects/{id}/"
            ? makeProject(["project.view"])
            : { count: 0, next: null, previous: null, results: [] },
        error: undefined,
        response: { ok: true, status: 200 },
      }),
    );
    render(<ProjectSettingsPage />, { wrapper });
    expect(
      await screen.findByText("Only an owner can change the project settings."),
    ).toBeTruthy();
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
    expect(screen.getByText("You cannot see this")).toBeTruthy();
  });

  it("audit list shows empty state when there are no events", async () => {
    render(
      <AuditEventList project={makeProject(["project.view", "audit.view"])} />,
      { wrapper },
    );
    expect(await screen.findByText("Nothing has been recorded yet.")).toBeTruthy();
  });
});
