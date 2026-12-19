import { describe, expect, it } from "vitest";

import {
  buildAddMenuItems,
  buildBottomTabs,
  buildNavGroups,
  isPathActive,
  ROUTE_METADATA,
} from "@/features/navigation";
import routeTable from "@/lib/route-table.json";

const ownerMembership = {
  role: "owner",
  capabilities: [
    "project.view",
    "project.manage",
    "members.manage",
    "catalog.write",
    "internal.view",
    "media.upload",
    "decisions.propose",
    "decisions.approve",
    "comments.write_shared",
    "budget.manage",
    "budget.view",
    "prices.view",
    "orders.write",
    "orders.view",
    "schedules.issue",
    "schedules.view",
    "reports.export",
    "audit.view",
  ],
};

const editorMembership = {
  role: "editor",
  capabilities: [
    "project.view",
    "catalog.write",
    "internal.view",
    "media.upload",
    "decisions.propose",
    "comments.write_shared",
    "budget.view",
    "prices.view",
    "orders.write",
    "orders.view",
    "schedules.issue",
    "schedules.view",
    "reports.export",
  ],
};

const builderMembership = {
  role: "builder",
  capabilities: ["project.view", "comments.write_shared", "schedules.view"],
};

const viewerMembership = {
  role: "viewer",
  capabilities: ["project.view", "schedules.view"],
};

function labelsFor(
  membership: { role: string; capabilities: string[] },
  projectId = "project-1",
) {
  return buildNavGroups({
    membership,
    projectId,
    pathname: `/projects/${projectId}/rooms`,
  }).flatMap((group) =>
    group.items.map((item) => item.resolvedLabel),
  );
}

describe("navigation config", () => {
  it("route metadata covers exactly the 30 exported route shapes", () => {
    const shared = routeTable.routes.map((route) => route.pattern).sort();
    const meta = ROUTE_METADATA.map((route) => route.pattern).sort();
    expect(meta).toEqual(shared);
    expect(meta).toHaveLength(30);
  });

  it("owner nav exposes every destination and marks the current item", () => {
    const groups = buildNavGroups({
      membership: ownerMembership,
      projectId: "project-1",
      pathname: "/projects/project-1/rooms",
    });
    expect(groups.map((group) => group.label)).toEqual([
      "Plan",
      "Money",
      "Project",
      "Account",
    ]);
    const labels = groups.flatMap((group) =>
      group.items.map((item) => item.resolvedLabel),
    );
    expect(labels).toEqual([
      "Rooms",
      "Renovation items",
      "Stores",
      "Store visits",
      "Budget",
      "Orders",
      "Schedules",
      "Overview",
      "Files",
      "Members",
      "Settings",
      "Audit log",
      "Account settings",
    ]);
    const rooms = groups[0]?.items[0];
    expect(rooms?.resolvedHref).toBe("/projects/project-1/rooms");
    expect(rooms?.active).toBe(true);
    const overview = groups[2]?.items[0];
    expect(overview?.active).toBe(false);
  });

  it("editor nav hides project management destinations", () => {
    const labels = labelsFor(editorMembership);
    expect(labels).toContain("Rooms");
    expect(labels).toContain("Stores");
    expect(labels).toContain("Budget");
    expect(labels).toContain("Orders");
    expect(labels).toContain("Schedules");
    expect(labels).not.toContain("Settings");
    expect(labels).not.toContain("Members");
    expect(labels).not.toContain("Audit log");
  });

  it("external builder nav preserves ADR 0025 destinations and labels", () => {
    const labels = labelsFor(builderMembership);
    expect(labels).toContain("Overview");
    expect(labels).toContain("Rooms");
    expect(labels).toContain("Approved selections");
    expect(labels).toContain("Files");
    expect(labels).toContain("Schedules");
    expect(labels).toContain("Account settings");
    expect(labels).not.toContain("Renovation items");
    expect(labels).not.toContain("Stores");
    expect(labels).not.toContain("Store visits");
    expect(labels).not.toContain("Settings");
    expect(labels).not.toContain("Members");
    expect(labels).not.toContain("Audit log");
    expect(labels).not.toContain("Orders");
    expect(labels).not.toContain("Budget");
  });

  it("external viewer gets optional Orders and Budget only with capabilities", () => {
    const plain = labelsFor(viewerMembership);
    expect(plain).not.toContain("Orders");
    expect(plain).not.toContain("Budget");
    const allowed = labelsFor({
      role: "viewer",
      capabilities: [
        "project.view",
        "schedules.view",
        "orders.view",
        "budget.view",
      ],
    });
    expect(allowed).toContain("Orders");
    expect(allowed).toContain("Budget");
    expect(allowed).toContain("Approved selections");
  });

  it("shows only Projects and Account outside a project context", () => {
    const groups = buildNavGroups({
      membership: ownerMembership,
      projectId: null,
      pathname: "/projects",
    });
    expect(
      groups.flatMap((group) => group.items.map((item) => item.resolvedLabel)),
    ).toEqual(["Projects", "Account settings"]);
  });

  it("phone bottom tabs are capability-aware", () => {
    const internal = buildBottomTabs(ownerMembership);
    expect(internal.map((tab) => tab.label)).toEqual([
      "Stores",
      "Items",
      "Rooms",
      "Home",
    ]);
    expect(internal[0]?.href("project-1")).toBe(
      "/projects/project-1/visits",
    );
    expect(internal[1]?.href("project-1")).toBe(
      "/projects/project-1/requirements",
    );
    expect(internal[2]?.href("project-1")).toBe(
      "/projects/project-1/rooms",
    );
    expect(internal[3]?.href("project-1")).toBe("/projects/project-1");

    const external = buildBottomTabs(builderMembership);
    expect(external.map((tab) => tab.label)).toEqual([
      "Approved selections",
      "Rooms",
      "Home",
    ]);
    expect(buildBottomTabs(viewerMembership).map((tab) => tab.label)).toEqual([
      "Approved selections",
      "Rooms",
      "Home",
    ]);
  });

  it("filters AddMenu actions by capability and makes externals a no-op", () => {
    expect(buildAddMenuItems(builderMembership)).toEqual([]);
    expect(buildAddMenuItems(viewerMembership)).toEqual([]);
    expect(
      buildAddMenuItems({
        role: "owner",
        capabilities: ["project.view", "catalog.write", "internal.view"],
      }).map((item) => item.label),
    ).toEqual([
      "Store visit",
      "Product photo",
      "Renovation item",
      "Room",
      "Store",
    ]);
    expect(
      buildAddMenuItems({
        role: "editor",
        capabilities: ["project.view", "catalog.write"],
      }).map((item) => item.label),
    ).toEqual(["Product photo", "Renovation item", "Room"]);
  });

  it("matches active paths including nested details and exact items", () => {
    expect(
      isPathActive("/projects/p1/rooms/room-1/", "/projects/p1/rooms"),
    ).toBe(true);
    expect(
      isPathActive("/projects/p1/rooms", "/projects/p1/rooms/"),
    ).toBe(true);
    expect(
      isPathActive("/projects/p1/rooms", "/projects/p1", true),
    ).toBe(false);
    expect(isPathActive("/projects/p1/", "/projects/p1", true)).toBe(true);
    expect(isPathActive("/account/", "/account", true)).toBe(true);
  });
});
