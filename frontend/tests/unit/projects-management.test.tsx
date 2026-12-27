import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import type { ReactNode } from "react";
import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

const { pushMock, replaceMock, getMock, postMock, patchMock } = vi.hoisted(
  () => ({
    pushMock: vi.fn(),
    replaceMock: vi.fn(),
    getMock: vi.fn(),
    postMock: vi.fn(),
    patchMock: vi.fn(),
  }),
);

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
  usePathname: () => "/projects/project-1/members",
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: patchMock, DELETE: vi.fn() },
  };
});

import {
  AuditEventList,
  InvitationsList,
  MembersPage,
  ProjectDangerZone,
  ProjectProvider,
  ProjectSettingsForm,
  type Membership,
  type ProjectDetail,
} from "@/features/projects";

afterEach(() => cleanup());

beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false;
  };
});

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

function err(status: number, body: unknown) {
  return { data: undefined, error: body, response: { ok: false, status } };
}

const ownerMember = {
  id: "member-1",
  user_email: "owner@example.com",
  display_name: "Olivia Owner",
  role: "owner",
  can_approve: true,
  can_view_prices: false,
  can_view_budget: false,
  can_view_orders: false,
  expires_at: null,
} as unknown as Membership;

const builderMember = {
  id: "member-2",
  user_email: "builder@example.com",
  display_name: "Bob Builder",
  role: "builder",
  can_approve: false,
  can_view_prices: true,
  can_view_budget: true,
  can_view_orders: true,
  expires_at: "2026-06-01T10:00:00Z",
} as unknown as Membership;

function makeProject(overrides: Partial<ProjectDetail> = {}): ProjectDetail {
  return {
    id: "project-1",
    name: "Kitchen renovation",
    status: "active",
    description: "Replace the kitchen units",
    address: "1 Fictional Street",
    currency: "EUR",
    price_basis: "inclusive",
    created_by: "user-1",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    my_membership: {
      id: "member-1",
      role: "owner",
      capabilities: [
        "project.view",
        "project.manage",
        "members.manage",
        "audit.view",
        "internal.view",
      ],
    },
    ...overrides,
  } as ProjectDetail;
}

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset();
  patchMock.mockReset();
  pushMock.mockReset();
  replaceMock.mockReset();
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText: vi.fn().mockResolvedValue(undefined) },
  });
});

/** GET answers per list; everything else is empty. */
function mockLists({
  members = [ownerMember, builderMember] as unknown[],
  invitations = [] as unknown[],
} = {}) {
  getMock.mockImplementation((path: string) => {
    const results = path.endsWith("/members/")
      ? members
      : path.endsWith("/invitations/")
        ? invitations
        : [];
    return Promise.resolve(
      ok({ count: results.length, next: null, previous: null, results }),
    );
  });
}

function openOptions(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `Options for ${name}` }), {
    key: "Enter",
  });
}

const problem = (status: number, message: string, details = {}) =>
  err(status, { error: { code: "error", message, details, request_id: "r" } });

describe("inviting someone", () => {
  function openInvite() {
    mockLists();
    render(<MembersPage project={makeProject()} />, { wrapper });
    fireEvent.click(screen.getByRole("button", { name: "Invite" }));
    return screen.getByRole("dialog");
  }

  it("creates an invitation, shows the one-time link, and copies it", async () => {
    postMock.mockResolvedValueOnce(ok({ invitation_token: "tok-123" }));
    const sheet = openInvite();
    fireEvent.change(within(sheet).getByLabelText("Email address"), {
      target: { value: "  builder@example.com  " },
    });
    fireEvent.click(within(sheet).getByRole("radio", { name: "Builder" }));
    fireEvent.click(within(sheet).getByLabelText("Can see prices"));
    fireEvent.click(within(sheet).getByRole("button", { name: "Create invitation" }));

    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/invitations/",
    );
    expect(postMock.mock.calls[0]?.[1]?.body).toEqual({
      email: "builder@example.com",
      role: "builder",
      can_approve: false,
      can_view_prices: true,
      can_view_budget: false,
      can_view_orders: false,
      membership_expires_at: null,
      require_mfa: false,
    });

    const link = `${window.location.origin}/invite/tok-123`;
    const linkBox = await screen.findByTestId("invitation-link");
    expect(linkBox.textContent).toContain(link);
    expect(linkBox.textContent).toContain("shown once");
    fireEvent.click(within(linkBox).getByRole("button", { name: "Copy link" }));
    await waitFor(() =>
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(link),
    );
    expect(await within(linkBox).findByRole("button", { name: "Copied" })).toBeTruthy();
    const mail = new URL(
      within(linkBox)
        .getByRole("link", { name: "Email this link" })
        .getAttribute("href") ?? "",
    );
    expect(mail.protocol).toBe("mailto:");
    expect(decodeURIComponent(mail.pathname)).toBe("builder@example.com");
    expect(mail.searchParams.get("body")).toContain(link);
  });

  it("can end the access after 30 days", async () => {
    postMock.mockResolvedValueOnce(ok({ invitation_token: "tok-1" }));
    const sheet = openInvite();
    fireEvent.change(within(sheet).getByLabelText("Email address"), {
      target: { value: "builder@example.com" },
    });
    fireEvent.click(within(sheet).getByRole("radio", { name: "After 30 days" }));
    fireEvent.click(within(sheet).getByRole("button", { name: "Create invitation" }));
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    const ends = new Date(postMock.mock.calls[0]?.[1]?.body.membership_expires_at);
    const days = (ends.getTime() - Date.now()) / 86_400_000;
    expect(days).toBeGreaterThan(29);
    expect(days).toBeLessThan(31.1);
  });

  it("drops rights that do not fit the role, and reports failures", async () => {
    const sheet = openInvite();
    fireEvent.change(within(sheet).getByLabelText("Email address"), {
      target: { value: "editor@example.com" },
    });
    fireEvent.click(within(sheet).getByLabelText("Can see the budget"));
    fireEvent.click(within(sheet).getByRole("radio", { name: "Editor" }));
    expect(within(sheet).queryByLabelText("Can see the budget")).toBeNull();
    expect(within(sheet).getByLabelText("Can approve decisions")).toBeTruthy();

    postMock.mockResolvedValueOnce(ok({}));
    fireEvent.click(within(sheet).getByRole("button", { name: "Create invitation" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Could not create the invitation.",
    );
    expect(postMock.mock.calls[0]?.[1]?.body).toMatchObject({
      role: "editor",
      can_view_budget: false,
    });

    postMock.mockResolvedValueOnce(
      problem(400, "Invalid", { email: ["Already invited."] }),
    );
    fireEvent.click(within(sheet).getByRole("button", { name: "Create invitation" }));
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toContain("Already invited."),
    );
  });
});

describe("members", () => {
  it("leaves out people whose access was withdrawn", async () => {
    mockLists({
      members: [ownerMember, { ...builderMember, revoked_at: "2026-01-05T10:00:00Z" }],
    });
    render(<MembersPage project={makeProject()} />, { wrapper });
    expect(await screen.findByText("Olivia Owner")).toBeTruthy();
    expect(screen.queryByText("Bob Builder")).toBeNull();
  });

  it("lists what each member may see and changes a role", async () => {
    mockLists();
    patchMock.mockResolvedValue(ok(builderMember));
    render(<MembersPage project={makeProject()} />, { wrapper });
    expect(await screen.findByText("Olivia Owner")).toBeTruthy();
    expect(screen.getByText(/Also sees prices, budget, orders/)).toBeTruthy();
    expect(screen.getByText(/Access ends 1 Jun 2026/)).toBeTruthy();

    openOptions("Bob Builder");
    fireEvent.click(await screen.findByRole("menuitem", { name: "Change access" }));
    const sheet = await screen.findByRole("dialog");
    fireEvent.click(within(sheet).getByRole("radio", { name: "Viewer" }));
    patchMock.mockResolvedValueOnce(problem(409, "Last owner cannot be demoted."));
    fireEvent.click(within(sheet).getByRole("button", { name: "Save access" }));
    expect((await within(sheet).findByRole("alert")).textContent).toContain(
      "Last owner cannot be demoted.",
    );
    fireEvent.click(within(sheet).getByRole("button", { name: "Save access" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(patchMock.mock.calls[1]?.[0]).toBe(
      "/api/v1/projects/{project_id}/members/{id}/",
    );
    // The end date was not touched, so it keeps its exact time.
    expect(patchMock.mock.calls[1]?.[1]?.body).toEqual({
      role: "viewer",
      can_approve: false,
      can_view_prices: true,
      can_view_budget: true,
      can_view_orders: true,
      expires_at: "2026-06-01T10:00:00Z",
      require_mfa: false,
    });
  });

  it("removes a member after confirmation and shows a refusal", async () => {
    mockLists();
    render(<MembersPage project={makeProject()} />, { wrapper });
    await screen.findByText("Bob Builder");
    postMock.mockResolvedValueOnce(problem(409, "Cannot revoke last owner."));
    openOptions("Olivia Owner");
    fireEvent.click(await screen.findByRole("menuitem", { name: "Remove from project" }));
    const dialog = await screen.findByRole("dialog", { name: "Remove Olivia Owner?" });
    expect(dialog.textContent).toContain("lose access to this project immediately");
    fireEvent.click(within(dialog).getByRole("button", { name: "Remove" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Cannot revoke last owner.",
    );
    expect(postMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/members/{id}/revoke/",
    );
  });

  it("is read-only without members.manage and closed to external members", async () => {
    mockLists();
    const editor = makeProject({
      my_membership: { id: "m3", role: "editor", capabilities: ["internal.view"] },
    } as unknown as Partial<ProjectDetail>);
    const { unmount } = render(<MembersPage project={editor} />, { wrapper });
    expect(await screen.findByText("Olivia Owner")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Invite" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Options for/ })).toBeNull();
    expect(
      getMock.mock.calls.some((call) => String(call[0]).includes("invitations")),
    ).toBe(false);
    unmount();

    getMock.mockClear();
    const builder = makeProject({
      my_membership: { id: "m2", role: "builder", capabilities: ["project.view"] },
    } as unknown as Partial<ProjectDetail>);
    render(<MembersPage project={builder} />, { wrapper });
    expect(screen.getByText("Members are managed by the project owner.")).toBeTruthy();
    expect(getMock).not.toHaveBeenCalled();
  });

  it("shows a load error", async () => {
    getMock.mockResolvedValue(problem(500, "Server exploded"));
    render(<MembersPage project={makeProject()} />, { wrapper });
    expect((await screen.findAllByText("Server exploded")).length).toBeGreaterThan(0);
  });
});

describe("open invitations", () => {
  const invitation = {
    id: "inv-1",
    email: "pending@example.com",
    role: "builder",
    expires_at: "2099-07-01T10:00:00Z",
    accepted_at: null,
    revoked_at: null,
  };

  it("lists only open ones and cancels them after confirmation", async () => {
    mockLists({
      invitations: [
        invitation,
        { ...invitation, id: "inv-2", email: "in@example.com", accepted_at: "2026-01-02T10:00:00Z" },
        { ...invitation, id: "inv-3", email: "out@example.com", revoked_at: "2026-01-03T10:00:00Z" },
      ],
    });
    render(<InvitationsList projectId="project-1" />, { wrapper });
    expect(await screen.findByText("pending@example.com")).toBeTruthy();
    expect(screen.queryByText("in@example.com")).toBeNull();
    expect(screen.queryByText("out@example.com")).toBeNull();

    postMock.mockResolvedValueOnce(problem(400, "Bad"));
    fireEvent.click(
      screen.getByRole("button", { name: "Cancel invitation for pending@example.com" }),
    );
    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("The link for pending@example.com stops working");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel invitation" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Bad");
    expect(postMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/invitations/{id}/revoke/",
    );
  });

  it("shows nothing when there are none", async () => {
    mockLists();
    const { container } = render(<InvitationsList projectId="project-1" />, { wrapper });
    await waitFor(() => expect(getMock).toHaveBeenCalled());
    expect(container.innerHTML).toBe("");
  });
});

describe("ProjectProvider", () => {
  it("renders its children without repeating the project details", async () => {
    getMock.mockResolvedValue(ok(makeProject()));

    render(
      <ProjectProvider>
        <p>Child content</p>
      </ProjectProvider>,
      { wrapper },
    );
    expect(await screen.findByText("Child content")).toBeTruthy();
    // Every page has its own title; the project name is in the menu.
    expect(screen.queryByRole("heading")).toBeNull();
    expect(screen.queryByText("1 Fictional Street")).toBeNull();
  });

  it("shows shared-with-you and the archived banner for external members", async () => {
    const archived = makeProject({
      status: "archived",
      my_membership: {
        id: "m2",
        role: "builder",
        capabilities: ["project.view"],
      },
    } as unknown as Partial<ProjectDetail>);
    getMock.mockResolvedValue(ok(archived));

    render(
      <ProjectProvider>
        <span />
      </ProjectProvider>,
      { wrapper },
    );
    expect(await screen.findByText(/Shared with you/)).toBeTruthy();
    expect(screen.getByText(/This project is archived/)).toBeTruthy();
  });

  it("renders not-found for 404 and generic errors otherwise", async () => {
    getMock.mockResolvedValueOnce(
      err(404, {
        error: {
          code: "not_found",
          message: "Not found",
          details: {},
          request_id: "r8",
        },
      }),
    );
    const { unmount } = render(
      <ProjectProvider>
        <span />
      </ProjectProvider>,
      { wrapper },
    );
    expect(await screen.findByText("Project not found")).toBeTruthy();
    unmount();

    getMock.mockResolvedValueOnce(
      err(500, {
        error: {
          code: "server_error",
          message: "Backend offline",
          details: {},
          request_id: "r9",
        },
      }),
    );
    render(
      <ProjectProvider>
        <span />
      </ProjectProvider>,
      { wrapper },
    );
    expect(await screen.findByText("Backend offline")).toBeTruthy();
  });
});

describe("ProjectDangerZone", () => {
  it("archives an active project after confirmation", async () => {
    postMock.mockResolvedValue(ok(makeProject({ status: "archived" })));
    render(<ProjectDangerZone project={makeProject()} />, { wrapper });
    expect(
      screen.getByRole("heading", { name: "Archive project" }),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Archive project" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Archive project" }),
    );
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0]?.[0]).toBe("/api/v1/projects/{id}/archive/");
  });

  it("restores an archived project and handles archive errors", async () => {
    const archivedOwner = makeProject({ status: "archived" });
    postMock.mockResolvedValueOnce(ok(makeProject()));
    const { unmount } = render(
      <ProjectDangerZone project={archivedOwner} />,
      { wrapper },
    );
    fireEvent.click(screen.getByRole("button", { name: "Restore project" }));
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0]?.[0]).toBe("/api/v1/projects/{id}/restore/");
    unmount();

    postMock.mockReset();
    postMock.mockResolvedValueOnce(
      err(409, {
        error: {
          code: "conflict",
          message: "Project is locked.",
          details: {},
          request_id: "r7",
        },
      }),
    );
    render(<ProjectDangerZone project={makeProject()} />, { wrapper });
    fireEvent.click(screen.getByRole("button", { name: "Archive project" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Archive project" }),
    );
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Project is locked.",
    );
  });

  it("hides archive/restore controls without project.manage", () => {
    const external = makeProject({
      my_membership: {
        id: "m2",
        role: "builder",
        capabilities: ["project.view"],
      },
    } as unknown as Partial<ProjectDetail>);
    render(<ProjectDangerZone project={external} />, { wrapper });
    expect(screen.queryByRole("heading")).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Archive project" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Restore project" }),
    ).toBeNull();
  });
});

describe("ProjectSettingsForm", () => {
  it("saves settings, surfaces lock and generic errors", async () => {
    patchMock.mockResolvedValueOnce(ok(makeProject()));
    const { unmount } = render(
      <ProjectSettingsForm project={makeProject()} />,
      { wrapper },
    );
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "  New name  " },
    });
    fireEvent.change(screen.getByLabelText("Currency"), {
      target: { value: "gbp" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect((await screen.findByRole("status")).textContent).toContain(
      "Settings saved.",
    );
    expect(patchMock.mock.calls[0]?.[1]?.body).toMatchObject({
      name: "New name",
      currency: "GBP",
    });
    unmount();

    patchMock.mockResolvedValueOnce(
      err(409, {
        error: {
          code: "conflict",
          message: "Locked",
          details: {},
          request_id: "r10",
        },
      }),
    );
    const locked = render(<ProjectSettingsForm project={makeProject()} />, {
      wrapper,
    });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    const alerts = await screen.findAllByRole("alert");
    expect(
      alerts.some((alert) =>
        alert.textContent?.includes(
          "The currency and price basis are fixed",
        ),
      ),
    ).toBe(true);
    locked.unmount();

    patchMock.mockResolvedValueOnce(
      err(400, {
        error: {
          code: "validation_error",
          message: "Bad settings",
          details: {},
          request_id: "r11",
        },
      }),
    );
    render(<ProjectSettingsForm project={makeProject()} />, { wrapper });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Bad settings",
    );
  });
});

describe("AuditEventList", () => {
  it("groups events by day, including those of the system", async () => {
    getMock.mockResolvedValue(
      ok({
        count: 2,
        next: null,
        previous: null,
        results: [
          {
            id: "ev-1",
            event_type: "project.created",
            actor_email: "owner@example.com",
            target_type: "project",
            target_id: "project-1",
            created_at: "2026-01-01T10:00:00Z",
          },
          {
            id: "ev-2",
            event_type: "membership.expired_noted",
            actor_email: null,
            target_type: "membership",
            target_id: null,
            created_at: "2026-01-02T10:00:00Z",
          },
        ],
      }),
    );
    render(<AuditEventList project={makeProject()} />, { wrapper });
    expect(await screen.findByText("Project created")).toBeTruthy();
    expect(screen.getByText("owner@example.com")).toBeTruthy();
    expect(screen.getByText("Member access ended")).toBeTruthy();
    expect(screen.getByText("System")).toBeTruthy();
    // One heading per day.
    expect(screen.getAllByRole("heading")).toHaveLength(2);
  });

  it("renders forbidden for API 403 and generic errors otherwise", async () => {
    getMock.mockResolvedValueOnce(
      err(403, {
        error: {
          code: "forbidden",
          message: "No",
          details: {},
          request_id: "r12",
        },
      }),
    );
    const { unmount } = render(<AuditEventList project={makeProject()} />, {
      wrapper,
    });
    expect(await screen.findByText("You cannot see this")).toBeTruthy();
    unmount();

    getMock.mockResolvedValueOnce(
      err(500, {
        error: {
          code: "server_error",
          message: "Audit unavailable",
          details: {},
          request_id: "r13",
        },
      }),
    );
    render(<AuditEventList project={makeProject()} />, { wrapper });
    expect(await screen.findByText("Audit unavailable")).toBeTruthy();
  });
});
