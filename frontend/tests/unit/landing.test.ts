import { afterEach, describe, expect, it } from "vitest";

import {
  defaultProjectLanding,
  isRememberedTab,
  preferencesKey,
  projectUiKey,
  readPreferences,
  readProjectUiState,
  readRememberedTab,
  REMEMBERED_TABS,
  tabForProjectPath,
  writePreferences,
  writeRememberedTab,
} from "@/features/navigation";

const internal = {
  role: "owner",
  capabilities: ["project.view", "internal.view", "catalog.write"],
};
const internalWithoutInternalView = {
  role: "owner",
  capabilities: ["project.view", "catalog.write"],
};
const builder = {
  role: "builder",
  capabilities: ["project.view", "schedules.view"],
};
const viewer = {
  role: "viewer",
  capabilities: ["project.view"],
};

afterEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
});

describe("default project landing", () => {
  it("opens phones on Rooms, where every plan starts", () => {
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 390,
        membership: internal,
      }),
    ).toBe("/projects/p1/rooms");
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 390,
        membership: internalWithoutInternalView,
      }),
    ).toBe("/projects/p1/rooms");
  });

  it("sends larger screens to Rooms for internal members", () => {
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 1440,
        membership: internal,
        rememberedTab: "stores",
      }),
    ).toBe("/projects/p1/rooms");
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 1023,
        membership: internal,
        rememberedTab: "rooms",
      }),
    ).toBe("/projects/p1/rooms");
  });

  it("remembers the last valid phone tab per device", () => {
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 390,
        membership: internal,
        rememberedTab: "rooms",
      }),
    ).toBe("/projects/p1/rooms");
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 390,
        membership: internal,
        rememberedTab: "items",
      }),
    ).toBe("/projects/p1/requirements");
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 390,
        membership: internal,
        rememberedTab: "home",
      }),
    ).toBe("/projects/p1");
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 390,
        membership: internal,
        rememberedTab: "stores",
      }),
    ).toBe("/projects/p1/visits");
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 390,
        membership: internal,
        rememberedTab: "photos",
      }),
    ).toBe("/projects/p1/files");
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 390,
        membership: internal,
        rememberedTab: "invalid-tab",
      }),
    ).toBe("/projects/p1/rooms");
    expect(
      defaultProjectLanding({
        projectId: "p1",
        viewportWidth: 390,
        membership: internalWithoutInternalView,
        rememberedTab: "stores",
      }),
    ).toBe("/projects/p1/rooms");
  });

  it("always sends external members to Approved selections", () => {
    for (const membership of [builder, viewer]) {
      for (const viewportWidth of [360, 390, 1024, 1440]) {
        expect(
          defaultProjectLanding({
            projectId: "p1",
            viewportWidth,
            membership,
            rememberedTab: "rooms",
          }),
        ).toBe("/projects/p1/requirements");
      }
    }
  });

  it("maps project paths onto remembered tabs", () => {
    expect(tabForProjectPath("/projects/p1/rooms", "p1")).toBe("rooms");
    expect(tabForProjectPath("/projects/p1/rooms/r1/", "p1")).toBe("rooms");
    expect(tabForProjectPath("/projects/p1/visits", "p1")).toBe("stores");
    expect(tabForProjectPath("/projects/p1/requirements", "p1")).toBe(
      "items",
    );
    expect(tabForProjectPath("/projects/p1/files", "p1")).toBe("photos");
    expect(tabForProjectPath("/projects/p1/", "p1")).toBe("home");
    expect(tabForProjectPath("/projects/p1/suppliers", "p1")).toBeNull();
  });

  it("recognises only the accepted remembered tab values", () => {
    expect(REMEMBERED_TABS).toEqual([
      "rooms",
      "stores",
      "items",
      "photos",
      "home",
    ]);
    expect(isRememberedTab("rooms")).toBe(true);
    expect(isRememberedTab("settings")).toBe(false);
    expect(isRememberedTab(null)).toBe(false);
  });
});

describe("local persistence helpers", () => {
  it("stores non-sensitive per-user/project state under documented keys", () => {
    expect(preferencesKey("u1")).toBe("rm:prefs:u1");
    expect(projectUiKey("u1", "p1")).toBe("rm:ui:u1:p1");
    expect(readPreferences("u1")).toEqual({});
    expect(readRememberedTab("u1", "p1")).toBeNull();

    writePreferences("u1", { sidebarCollapsed: true });
    expect(readPreferences("u1").sidebarCollapsed).toBe(true);
    expect(readPreferences("u2")).toEqual({});

    writeRememberedTab("u1", "p1", "rooms");
    expect(readRememberedTab("u1", "p1")).toBe("rooms");
    expect(readRememberedTab("u1", "p2")).toBeNull();
    expect(readRememberedTab("u2", "p1")).toBeNull();
    expect(readProjectUiState("u1", "p1")).toEqual({ lastTab: "rooms" });
  });

  it("parses corrupt or unexpected storage defensively", () => {
    window.localStorage.setItem(preferencesKey("u1"), "not-json");
    expect(readPreferences("u1")).toEqual({});
    window.localStorage.setItem(
      preferencesKey("u1"),
      JSON.stringify({ sidebarCollapsed: "yes" }),
    );
    expect(readPreferences("u1")).toEqual({ sidebarCollapsed: undefined });
    window.localStorage.setItem(
      projectUiKey("u1", "p1"),
      JSON.stringify({ lastTab: "store" }),
    );
    expect(readProjectUiState("u1", "p1")).toEqual({});
    expect(readRememberedTab("u1", "p1")).toBeNull();
  });
});
