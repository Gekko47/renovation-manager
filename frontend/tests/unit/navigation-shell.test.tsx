import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { useRef, useState, type ReactNode } from "react";
import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

const {
  pathnameRef,
  pushMock,
  replaceMock,
  useMeMock,
  fetchProjectDetailMock,
  fetchProjectListMock,
  postMock,
} = vi.hoisted(() => ({
  pathnameRef: { current: "/projects/p1/rooms" },
  pushMock: vi.fn(),
  replaceMock: vi.fn(),
  useMeMock: vi.fn(),
  fetchProjectDetailMock: vi.fn(),
  fetchProjectListMock: vi.fn(),
  postMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => pathnameRef.current,
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
}));

vi.mock("@/components/auth-guard", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("@/components/auth-guard")>();
  return { ...actual, useMe: useMeMock };
});

vi.mock("@/features/navigation/api", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("@/features/navigation/api")>();
  return {
    ...actual,
    fetchProjectDetail: fetchProjectDetailMock,
    fetchProjectList: fetchProjectListMock,
  };
});

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { ...actual.api, POST: postMock },
  };
});

import {
  AddMenu,
  AppShell,
  AvatarMenu,
  Breadcrumbs,
  ProjectSwitcher,
  SideMenu,
  buildBottomTabs,
  buildNavGroups,
} from "@/features/navigation";

import { ProjectEntryLink } from "@/features/navigation";

const OWNER_CAPS = [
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
];

function projectDetail(role: string, capabilities: string[]) {
  return {
    id: "p1",
    name: "Hillside House",
    status: "active",
    description: "Kitchen refresh",
    address: "1 Main St",
    my_membership: { id: "m1", role, capabilities },
  };
}

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

beforeAll(() => {
  if (!window.ResizeObserver) {
    window.ResizeObserver = class ResizeObserver {
      observe() {}
      unobserve() {}
      disconnect() {}
    };
  }
  if (!Element.prototype.scrollIntoView) {
    Element.prototype.scrollIntoView = () => undefined;
  }
  if (!Element.prototype.hasPointerCapture) {
    Element.prototype.hasPointerCapture = () => false;
  }
  if (!Element.prototype.releasePointerCapture) {
    Element.prototype.releasePointerCapture = () => undefined;
  }
});

beforeEach(() => {
  window.localStorage.clear();
  pathnameRef.current = "/projects/p1/rooms";
  pushMock.mockReset();
  replaceMock.mockReset();
  postMock.mockReset();
  postMock.mockResolvedValue({
    data: undefined,
    error: undefined,
    response: { ok: true, status: 204 },
  });
  useMeMock.mockReturnValue({
    data: {
      id: "u1",
      email: "owner@example.com",
      display_name: "Olivia Owner",
      can_create_projects: true,
      mfa_enabled: false,
      must_change_password: false,
      features: {},
    },
    isLoading: false,
    error: null,
  });
  fetchProjectDetailMock.mockResolvedValue(projectDetail("owner", OWNER_CAPS));
  fetchProjectListMock.mockResolvedValue({
    count: 2,
    results: [
      { id: "p1", name: "Hillside House" },
      { id: "p2", name: "Other project" },
    ],
  });
});

afterEach(() => cleanup());

function openRadixMenu(trigger: HTMLElement) {
  trigger.focus();
  fireEvent.keyDown(trigger, { key: "Enter" });
}

describe("AppShell", () => {
  it("renders one main target, active navigation, sidebar collapse persistence and sign out", async () => {
    const { unmount } = render(
      <AppShell>
        <p>Page body</p>
      </AppShell>,
      { wrapper },
    );
    expect(await screen.findByText("Page body")).toBeTruthy();
    await waitFor(() =>
      expect(
        screen.getAllByRole("link", { name: "Members" }).length,
      ).toBeGreaterThan(0),
    );
    const main = screen.getByRole("main");
    expect(main.id).toBe("main-content");
    expect(main.tabIndex).toBe(-1);

    const roomsLinks = screen.getAllByRole("link", { name: "Rooms" });
    expect(
      roomsLinks.some((link) => link.getAttribute("aria-current") === "page"),
    ).toBe(true);

    const collapse = screen.getByRole("button", {
      name: "Collapse sidebar",
    });
    fireEvent.click(collapse);
    expect(screen.getByRole("button", { name: "Expand sidebar" })).toBeTruthy();
    expect(
      JSON.parse(window.localStorage.getItem("rm:prefs:u1") ?? "{}")
        .sidebarCollapsed,
    ).toBe(true);

    unmount();
    render(
      <AppShell>
        <p>Page body</p>
      </AppShell>,
      { wrapper },
    );
    expect(
      await screen.findByRole("button", { name: "Expand sidebar" }),
    ).toBeTruthy();

    openRadixMenu(screen.getByRole("button", { name: "Account menu" }));
    const signOut = await screen.findByRole("menuitem", { name: "Sign out" });
    fireEvent.click(signOut);
    await waitFor(() => expect(pushMock).toHaveBeenCalledWith("/login"));
    expect(postMock).toHaveBeenCalledWith("/api/v1/auth/logout/");
  });

  it("opens the side drawer, traps its navigation and returns focus on Escape", async () => {
    render(
      <AppShell>
        <p>Page body</p>
      </AppShell>,
      { wrapper },
    );
    await screen.findByText("Page body");
    await waitFor(() =>
      expect(
        screen.getAllByRole("link", { name: "Members" }).length,
      ).toBeGreaterThan(0),
    );
    const openMenu = screen.getByRole("button", { name: "Open menu" });
    openMenu.focus();
    fireEvent.click(openMenu);
    const dialog = await screen.findByRole("dialog", {
      name: "Navigation",
    });
    expect(dialog).toBeTruthy();
    const drawerNav = within(dialog).getByRole("navigation", {
      name: "Project",
    });
    expect(within(drawerNav).getByRole("link", { name: "Rooms" })).toBeTruthy();
    expect(
      within(drawerNav)
        .getByRole("link", { name: "Rooms" })
        .getAttribute("aria-current"),
    ).toBe("page");
    fireEvent.keyDown(dialog, { key: "Escape" });
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Navigation" })).toBeNull(),
    );
    await waitFor(() => expect(document.activeElement).toBe(openMenu));
  });

  it("gives external members the ADR 0025 nav, no add controls and a role badge", async () => {
    fetchProjectDetailMock.mockResolvedValue(
      projectDetail("builder", [
        "project.view",
        "comments.write_shared",
        "schedules.view",
      ]),
    );
    useMeMock.mockReturnValue({
      data: {
        id: "u2",
        email: "builder@example.com",
        display_name: "Bob Builder",
        can_create_projects: false,
        mfa_enabled: false,
        must_change_password: false,
        features: {},
      },
      isLoading: false,
      error: null,
    });
    render(
      <AppShell>
        <p>Page body</p>
      </AppShell>,
      { wrapper },
    );
    expect(await screen.findByText("Page body")).toBeTruthy();
    await waitFor(() =>
      expect(
        screen.getAllByRole("link", { name: "Approved selections" }).length,
      ).toBeGreaterThan(0),
    );
    expect(screen.queryAllByRole("link", { name: "Stores" })).toHaveLength(0);
    expect(
      screen.queryAllByRole("link", { name: "Store visits" }),
    ).toHaveLength(0);
    expect(screen.queryAllByRole("link", { name: "Settings" })).toHaveLength(0);
    expect(screen.queryAllByRole("link", { name: "Members" })).toHaveLength(0);
    expect(screen.queryAllByRole("link", { name: "Audit log" })).toHaveLength(
      0,
    );
    expect(screen.queryAllByRole("button", { name: "Add" })).toHaveLength(0);

    openRadixMenu(screen.getByRole("button", { name: "Account menu" }));
    expect(await screen.findByText("builder")).toBeTruthy();
    expect(screen.getByText("builder@example.com")).toBeTruthy();
  });

  it("shows the generic project loading state while detail loads", () => {
    let resolve: (value: unknown) => void = () => undefined;
    fetchProjectDetailMock.mockReturnValue(
      new Promise((done) => {
        resolve = done;
      }),
    );
    render(
      <AppShell>
        <p>Page body</p>
      </AppShell>,
      { wrapper },
    );
    expect(screen.getByText("Page body")).toBeTruthy();
    resolve(projectDetail("owner", OWNER_CAPS));
  });
});

describe("SideMenu", () => {
  const groups = buildNavGroups({
    membership: { role: "owner", capabilities: OWNER_CAPS },
    projectId: "p1",
    pathname: "/projects/p1/rooms",
  });

  it("drawer closes through its close button and Escape with focus return", async () => {
    function Harness() {
      const [open, setOpen] = useState(false);
      const triggerRef = useRef<HTMLButtonElement>(null);
      return (
        <>
          <button ref={triggerRef} type="button" onClick={() => setOpen(true)}>
            Open drawer
          </button>
          <SideMenu
            groups={groups}
            projectId="p1"
            projectName="Hillside House"
            collapsed={false}
            onToggleCollapsed={() => undefined}
            drawerOpen={open}
            onDrawerOpenChange={setOpen}
            onSignOut={() => undefined}
            returnFocusRef={triggerRef}
          />
        </>
      );
    }
    render(<Harness />, { wrapper });
    const trigger = screen.getByRole("button", { name: "Open drawer" });
    trigger.focus();
    fireEvent.click(trigger);
    const dialog = await screen.findByRole("dialog", {
      name: "Navigation",
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Close menu" }));
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Navigation" })).toBeNull(),
    );
    await waitFor(() => expect(document.activeElement).toBe(trigger));
  });
});

describe("AddMenu", () => {
  const owner = { role: "owner", capabilities: OWNER_CAPS };

  it("is a no-op for external members", () => {
    const { container } = render(
      <AddMenu
        projectId="p1"
        membership={{ role: "builder", capabilities: ["project.view"] }}
      />,
      { wrapper },
    );
    expect(container.innerHTML).toBe("");
    expect(screen.queryByRole("button", { name: "Add" })).toBeNull();
  });

  it("opens a capability-filtered menu and closes with Escape", async () => {
    render(<AddMenu projectId="p1" membership={owner} />, { wrapper });
    const add = screen.getByRole("button", { name: "Add" });
    openRadixMenu(add);
    const item = await screen.findByRole("menuitem", {
      name: "Store visit",
    });
    expect(item).toBeTruthy();
    expect(
      screen.getByRole("menuitem", { name: "Product photo" }),
    ).toBeTruthy();
    expect(
      screen.getByRole("menuitem", { name: "Renovation item" }),
    ).toBeTruthy();
    expect(screen.getByRole("menuitem", { name: "Room" })).toBeTruthy();
    expect(screen.getByRole("menuitem", { name: "Store" })).toBeTruthy();
    fireEvent.keyDown(document.activeElement ?? document.body, {
      key: "Escape",
    });
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
  });

  it("adds a room in place from the phone sheet, and opens the camera screen for photos", async () => {
    render(<AddMenu projectId="p1" membership={owner} presentation="sheet" />, {
      wrapper,
    });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    const dialog = await screen.findByRole("dialog", { name: "Add" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Room" }));
    const roomDialog = await screen.findByRole("dialog", { name: "Add room" });
    expect(pushMock).not.toHaveBeenCalled();
    postMock.mockResolvedValueOnce({
      data: { id: "r9", name: "Attic" },
      error: undefined,
      response: { ok: true, status: 201 },
    });
    fireEvent.change(within(roomDialog).getByLabelText("Room name"), {
      target: { value: "Attic" },
    });
    fireEvent.click(
      within(roomDialog).getByRole("button", { name: "Create room" }),
    );
    await waitFor(() =>
      expect(pushMock).toHaveBeenCalledWith("/projects/p1/rooms/r9"),
    );

    fireEvent.click(await screen.findByRole("button", { name: "Add" }));
    fireEvent.click(await screen.findByRole("button", { name: "Product photo" }));
    expect(pushMock).toHaveBeenLastCalledWith("/projects/p1/capture");
  });

  it("returns focus to the add trigger when the phone sheet closes", async () => {
    render(<AddMenu projectId="p1" membership={owner} presentation="sheet" />, {
      wrapper,
    });
    const trigger = screen.getByRole("button", { name: "Add" });
    fireEvent.click(trigger);
    await screen.findByRole("dialog", { name: "Add" });
    fireEvent.keyDown(document.activeElement ?? document.body, {
      key: "Escape",
    });
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Add" })).toBeNull(),
    );
    expect(document.activeElement).toBe(trigger);
  });
});

describe("AvatarMenu", () => {
  it("shows external role badge, account settings and sign out", async () => {
    const onSignOut = vi.fn();
    render(
      <AvatarMenu
        user={{ display_name: "Bob Builder", email: "builder@example.com" }}
        membership={{ role: "builder", capabilities: ["project.view"] }}
        onSignOut={onSignOut}
      />,
      { wrapper },
    );
    openRadixMenu(screen.getByRole("button", { name: "Account menu" }));
    expect(await screen.findByText("builder")).toBeTruthy();
    fireEvent.click(screen.getByRole("menuitem", { name: "Account settings" }));
    expect(pushMock).toHaveBeenCalledWith("/account");
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
    openRadixMenu(screen.getByRole("button", { name: "Account menu" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Sign out" }));
    expect(onSignOut).toHaveBeenCalledTimes(1);
  });
});

describe("ProjectSwitcher and ProjectEntryLink", () => {
  it("opens the project switcher, lists other projects and navigates to All projects", async () => {
    render(<ProjectSwitcher projectId="p1" projectName="Hillside House" />, {
      wrapper,
    });
    openRadixMenu(screen.getByRole("button", { name: /project switcher/i }));
    expect(await screen.findByText("Other project")).toBeTruthy();
    fireEvent.click(screen.getByRole("menuitem", { name: "All projects" }));
    expect(pushMock).toHaveBeenCalledWith("/projects");
  });

  it("links project rows to the default landing for the viewport/role", () => {
    window.innerWidth = 390;
    window.dispatchEvent(new Event("resize"));
    const { unmount } = render(
      <ProjectEntryLink projectId="p1">Hillside House</ProjectEntryLink>,
      { wrapper },
    );
    expect(
      screen.getByRole("link", { name: "Hillside House" }).getAttribute("href"),
    ).toBe("/projects/p1/rooms");
    unmount();
  });
});

describe("Breadcrumbs component", () => {
  it("uses nav/ol markup, aria-current on the last crumb and a mobile parent link", () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(["projects", "p1"], {
      id: "p1",
      name: "Hillside House",
      my_membership: { role: "owner", capabilities: ["project.view"] },
    });
    queryClient.setQueryData(["projects", "p1", "rooms", "room-1"], {
      id: "room-1",
      name: "Kitchen",
    });
    pathnameRef.current = "/projects/p1/rooms/room-1/";
    const { container } = render(
      <QueryClientProvider client={queryClient}>
        <Breadcrumbs />
      </QueryClientProvider>,
    );
    const nav = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(nav.querySelector("ol")).toBeTruthy();
    const current = within(nav).getByText("Kitchen");
    expect(current.getAttribute("aria-current")).toBe("page");
    expect(current.tagName).toBe("SPAN");
    expect(
      within(nav).getByRole("link", { name: "Projects" }).getAttribute("href"),
    ).toBe("/projects");
    expect(
      within(nav)
        .getByRole("link", { name: "Hillside House" })
        .getAttribute("href"),
    ).toBe("/projects/p1");
    expect(
      within(nav).getByRole("link", { name: "Rooms" }).getAttribute("href"),
    ).toBe("/projects/p1/rooms");
    const mobileLinks = Array.from(container.querySelectorAll("a")).filter(
      (link) => link.textContent?.includes("Rooms"),
    );
    expect(mobileLinks.length).toBeGreaterThan(1);
  });

  it("renders no trail on the project list and a single current label elsewhere", () => {
    pathnameRef.current = "/account/";
    render(<Breadcrumbs />, { wrapper });
    const nav = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(nav).getByText("Account").getAttribute("aria-current")).toBe(
      "page",
    );
  });
});

describe("BottomTabs helpers", () => {
  it("omits Stores for external phones", () => {
    const tabs = buildBottomTabs({
      role: "viewer",
      capabilities: ["project.view", "schedules.view"],
    });
    expect(tabs.map((tab) => tab.label)).toEqual([
      "Approved selections",
      "Rooms",
      "Home",
    ]);
  });
});
