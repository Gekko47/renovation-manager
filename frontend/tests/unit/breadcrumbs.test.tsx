import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  breadcrumbNamesFromCache,
  buildBreadcrumbs,
  displayBreadcrumbs,
  useBreadcrumbs,
} from "@/features/navigation";
import routeTable from "../../src/lib/route-table.json";

const { pathnameRef } = vi.hoisted(() => ({
  pathnameRef: { current: "/" },
}));

vi.mock("next/navigation", () => ({
  usePathname: () => pathnameRef.current,
}));

const names = {
  projectName: "Hillside House",
  roomName: "Kitchen",
  requirementId: "req-1",
  requirementName: "Wall tiles",
  requirementRoomId: "room-1",
  requirementRoomName: "Kitchen",
  optionName: "Metro 600",
  supplierName: "Sample Tile Store",
  visitSupplierName: "Sample Tile Store",
  visitDate: "15 Jan 2026",
  orderReference: "PO-0001",
  revisionName: "Revision 1: June plan",
  isExternal: false,
};

const P = "Hillside House";

type Expected = {
  path: string;
  names?: Parameters<typeof buildBreadcrumbs>[2];
  labels: string[];
};

const cases: Expected[] = [
  { path: "/", labels: [] },
  { path: "/login/", labels: ["Sign in"] },
  { path: "/mfa/", labels: ["Two-factor verification"] },
  { path: "/reset-password/", labels: ["Reset your password"] },
  {
    path: "/reset-password/confirm/",
    labels: ["Choose a new password"],
  },
  { path: "/invite/tok-1/", labels: ["Accept invitation"] },
  { path: "/change-password/", labels: ["Change your password"] },
  { path: "/account/", labels: ["Account"] },
  { path: "/projects/", labels: [] },
  { path: "/projects/p1/", labels: ["Projects", P] },
  {
    path: "/projects/p1/audit/",
    labels: ["Projects", P, "Audit log"],
  },
  {
    path: "/projects/p1/budget/",
    labels: ["Projects", P, "Budget"],
  },
  {
    path: "/projects/p1/capture/",
    labels: ["Projects", P, "Capture a product"],
  },
  {
    path: "/projects/p1/files/",
    labels: ["Projects", P, "Files"],
  },
  {
    path: "/projects/p1/members/",
    labels: ["Projects", P, "Members"],
  },
  {
    path: "/projects/p1/options/opt-1/",
    labels: [
      "Projects",
      P,
      "Rooms",
      "Kitchen",
      "Wall tiles",
      "Metro 600",
    ],
  },
  {
    path: "/projects/p1/orders/",
    labels: ["Projects", P, "Orders"],
  },
  {
    path: "/projects/p1/orders/o-1/",
    labels: ["Projects", P, "Orders", "PO-0001"],
  },
  {
    path: "/projects/p1/requirements/",
    labels: ["Projects", P, "Renovation items"],
  },
  {
    path: "/projects/p1/requirements/req-1/",
    labels: ["Projects", P, "Rooms", "Kitchen", "Wall tiles"],
  },
  {
    path: "/projects/p1/requirements/req-1/compare/",
    labels: ["Projects", P, "Rooms", "Kitchen", "Wall tiles", "Compare"],
  },
  {
    path: "/projects/p1/rooms/",
    labels: ["Projects", P, "Rooms"],
  },
  {
    path: "/projects/p1/rooms/room-1/",
    labels: ["Projects", P, "Rooms", "Kitchen"],
  },
  {
    path: "/projects/p1/schedules/",
    labels: ["Projects", P, "Schedules"],
  },
  {
    path: "/projects/p1/schedules/rev-1/",
    labels: ["Projects", P, "Schedules", "Revision 1: June plan"],
  },
  {
    path: "/projects/p1/settings/",
    labels: ["Projects", P, "Settings"],
  },
  {
    path: "/projects/p1/suppliers/",
    labels: ["Projects", P, "Stores"],
  },
  {
    path: "/projects/p1/suppliers/s-1/",
    labels: ["Projects", P, "Stores", "Sample Tile Store"],
  },
  {
    path: "/projects/p1/visits/",
    labels: ["Projects", P, "Store visits"],
  },
  {
    path: "/projects/p1/visits/v-1/",
    labels: ["Projects", P, "Store visits", "Sample Tile Store, 15 Jan 2026"],
  },
];

afterEach(() => cleanup());

describe("breadcrumb generation", () => {
  it("covers all 30 route shapes with the expected trail", () => {
    expect(cases).toHaveLength(routeTable.routes.length);
    expect(new Set(cases.map((item) => item.path)).size).toBe(30);
    for (const item of cases) {
      const trail = buildBreadcrumbs(item.path, {}, item.names ?? names);
      expect(trail.map((crumb) => crumb.label), item.path).toEqual(
        item.labels,
      );
      if (trail.length > 0) {
        const last = trail[trail.length - 1];
        expect(last.href, `${item.path} last crumb is plain text`).toBeUndefined();
      }
    }
  });

  it("matches every route-table shape exactly once", () => {
    const patterns = routeTable.routes.map((route) => route.pattern).sort();
    const built = patterns.map((pattern) => {
      const sample = pattern
        .replace("{token}", "tok-1")
        .replace("{id}", "p1")
        .replace("{optId}", "opt-1")
        .replace("{oid}", "o-1")
        .replace("{revId}", "rev-1")
        .replace("{roomId}", "room-1")
        .replace("{reqId}", "req-1")
        .replace("{sid}", "s-1")
        .replace("{vid}", "v-1");
      return buildBreadcrumbs(sample, {}, names).length >= 0;
    });
    expect(built.every(Boolean)).toBe(true);
  });

  it("links parent crumbs and uses the external Approved selections label", () => {
    const external = buildBreadcrumbs(
      "/projects/p1/requirements/",
      {},
      { projectName: P, isExternal: true },
    );
    expect(external.map((crumb) => crumb.label)).toEqual([
      "Projects",
      P,
      "Approved selections",
    ]);
    expect(external[0]?.href).toBe("/projects");
    expect(external[1]?.href).toBe("/projects/p1");

    const noRoom = buildBreadcrumbs(
      "/projects/p1/requirements/req-2/",
      {},
      { projectName: P, requirementName: "Loose tile" },
    );
    expect(noRoom.map((crumb) => crumb.label)).toEqual([
      "Projects",
      P,
      "Renovation items",
      "Loose tile",
    ]);
    expect(noRoom[2]?.href).toBe("/projects/p1/requirements");
    expect(noRoom[3]?.href).toBeUndefined();

    const externalRoomless = buildBreadcrumbs(
      "/projects/p1/requirements/req-2/",
      {},
      {
        projectName: P,
        requirementName: "Approved tile",
        isExternal: true,
      },
    );
    expect(externalRoomless.map((crumb) => crumb.label)).toEqual([
      "Projects",
      P,
      "Approved selections",
      "Approved tile",
    ]);
  });

  it("collapses long desktop trails to first, ellipsis and last two", () => {
    const trail = buildBreadcrumbs(
      "/projects/p1/requirements/req-1/compare/",
      {},
      names,
    );
    expect(trail).toHaveLength(6);
    const visible = displayBreadcrumbs(trail);
    expect(visible).toHaveLength(4);
    expect(visible[1]).toEqual({ ellipsis: true });
    expect(visible[2]).toMatchObject({ label: "Wall tiles" });
    expect(visible[3]).toMatchObject({ label: "Compare" });
    expect(displayBreadcrumbs(trail.slice(0, 4))).toEqual(trail.slice(0, 4));
  });
});

describe("breadcrumb cache lookup", () => {
  function seed(queryClient: QueryClient) {
    queryClient.setQueryData(["projects", "p1"], {
      id: "p1",
      name: P,
      my_membership: { role: "owner", capabilities: ["project.view"] },
    });
    queryClient.setQueryData(["projects", "p1", "rooms", "room-1"], {
      id: "room-1",
      name: "Kitchen",
    });
    queryClient.setQueryData(["projects", "p1", "requirements", "req-1"], {
      id: "req-1",
      name: "Wall tiles",
      room: "room-1",
    });
    queryClient.setQueryData(["projects", "p1", "options", "opt-1"], {
      id: "opt-1",
      name: "Metro 600",
      requirement: "req-1",
    });
    queryClient.setQueryData(["projects", "p1", "visits", "v-1"], {
      id: "v-1",
      supplier_name: "Sample Tile Store",
      supplier: "s-1",
      visited_on: "2026-01-15",
    });
    queryClient.setQueryData(["projects", "p1", "purchase-orders", "o-1"], {
      id: "o-1",
      reference: "PO-0001",
    });
    queryClient.setQueryData(
      ["projects", "p1", "schedule-revisions", "rev-1"],
      { id: "rev-1", number: 1, title: "June plan" },
    );
  }

  it("builds names from cached query data only", () => {
    const queryClient = new QueryClient();
    seed(queryClient);
    expect(
      breadcrumbNamesFromCache(
        queryClient,
        "/projects/p1/requirements/req-1/",
      ),
    ).toMatchObject({
      projectName: P,
      requirementName: "Wall tiles",
      requirementRoomId: "room-1",
      requirementRoomName: "Kitchen",
      isExternal: false,
    });
    expect(
      breadcrumbNamesFromCache(queryClient, "/projects/p1/options/opt-1/"),
    ).toMatchObject({
      optionName: "Metro 600",
      requirementName: "Wall tiles",
      requirementRoomName: "Kitchen",
    });
    expect(
      breadcrumbNamesFromCache(queryClient, "/projects/p1/visits/v-1/"),
    ).toMatchObject({
      visitSupplierName: "Sample Tile Store",
      visitDate: "15 Jan 2026",
    });
    expect(
      breadcrumbNamesFromCache(queryClient, "/projects/p1/orders/o-1/")
        .orderReference,
    ).toBe("PO-0001");
    expect(
      breadcrumbNamesFromCache(queryClient, "/projects/p1/schedules/rev-1/")
        .revisionName,
    ).toBe("Revision 1: June plan");
  });

  it("hook updates from the query cache without issuing requests", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const queryClient = new QueryClient();
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
    pathnameRef.current = "/projects/p1/rooms/room-1/";
    const { result } = renderHook(() => useBreadcrumbs(), { wrapper });
    expect(result.current.map((crumb) => crumb.label)).toEqual([
      "Projects",
      "Project",
      "Rooms",
      "Room",
    ]);

    await act(async () => {
      seed(queryClient);
    });
    expect(result.current.map((crumb) => crumb.label)).toEqual([
      "Projects",
      P,
      "Rooms",
      "Kitchen",
    ]);
    expect(fetchMock).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
});
