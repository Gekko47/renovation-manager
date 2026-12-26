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
  ChangeMemberForm,
  CreateProjectForm,
  InvitationsList,
  InviteForm,
  MembersTable,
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

describe("CreateProjectForm", () => {
  it("sends trimmed writable fields and navigates to the created project", async () => {
    postMock.mockResolvedValueOnce(ok({ id: "project-9", name: "Kitchen" }));
    render(<CreateProjectForm />, { wrapper });

    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "  Kitchen  " },
    });
    fireEvent.change(screen.getByLabelText("Description (optional)"), {
      target: { value: "  New units  " },
    });
    fireEvent.change(screen.getByLabelText("Address (optional)"), {
      target: { value: "  2 Example Road  " },
    });
    fireEvent.change(screen.getByLabelText("Currency (optional)"), {
      target: { value: "eur" },
    });
    fireEvent.change(screen.getByLabelText("Price basis"), {
      target: { value: "inclusive" },
    });
    fireEvent.change(screen.getByLabelText("Default tax rate % (optional)"), {
      target: { value: "23" },
    });
    fireEvent.change(screen.getByLabelText("Timezone (optional)"), {
      target: { value: "  Europe/Dublin  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));

    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0]?.[0]).toBe("/api/v1/projects/");
    expect(postMock.mock.calls[0]?.[1]?.body).toEqual({
      name: "Kitchen",
      description: "New units",
      address: "2 Example Road",
      currency: "EUR",
      price_basis: "inclusive",
      default_tax_rate: "23",
      timezone: "Europe/Dublin",
    });
    await waitFor(() =>
      expect(pushMock).toHaveBeenCalledWith("/projects/project-9/rooms"),
    );
  });

  it("falls back to the project list when the response omits an id", async () => {
    postMock.mockResolvedValueOnce(ok({}));
    render(<CreateProjectForm />, { wrapper });
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "Kitchen" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    await waitFor(() => expect(pushMock).toHaveBeenCalledWith("/projects"));
  });

  it("validates required fields and shows API field errors", async () => {
    render(<CreateProjectForm />, { wrapper });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    expect(await screen.findByText("Enter a project name.")).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();

    postMock.mockResolvedValueOnce(
      err(400, {
        error: {
          code: "validation_error",
          message: "Invalid",
          details: { name: ["Name already in use."] },
          request_id: "r1",
        },
      }),
    );
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "Kitchen" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Name already in use.",
    );
  });

  it("falls back to a generic message for non-API failures", async () => {
    postMock.mockRejectedValueOnce(new Error("network down"));
    render(<CreateProjectForm />, { wrapper });
    fireEvent.change(screen.getByLabelText("Project name"), {
      target: { value: "Kitchen" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Could not create the project.",
    );
  });
});

describe("InviteForm", () => {
  it("creates an invitation, shows the one-time link, and copies it", async () => {
    postMock.mockResolvedValueOnce(ok({ invitation_token: "tok-123" }));
    render(<InviteForm projectId="project-1" />, { wrapper });

    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "  builder@example.com  " },
    });
    fireEvent.change(screen.getByLabelText("Role"), {
      target: { value: "builder" },
    });
    fireEvent.click(
      screen.getByLabelText("Can view prices (builder/viewer only)"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Send invitation" }));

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
    });

    const linkBox = screen.getByTestId("invitation-link");
    expect(linkBox.textContent).toContain(
      `${window.location.origin}/invite/tok-123`,
    );
    expect(linkBox.textContent).toContain("shown once");
    fireEvent.click(
      within(linkBox).getByRole("button", { name: "Copy invitation link" }),
    );
    await waitFor(() =>
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        `${window.location.origin}/invite/tok-123`,
      ),
    );
    expect(
      within(linkBox).getByRole("button", { name: "Copied" }),
    ).toBeTruthy();
    const openLink = within(linkBox).getByRole("link", {
      name: "Open invitation link",
    });
    expect(openLink.getAttribute("rel")).toBe("noopener noreferrer");
    const mail = new URL(
      within(linkBox).getByRole("link", { name: "Email this link" }).getAttribute("href") ?? "",
    );
    expect(mail.protocol).toBe("mailto:");
    expect(decodeURIComponent(mail.pathname)).toBe("builder@example.com");
    expect(mail.searchParams.get("body")).toContain(`${window.location.origin}/invite/tok-123`);
  });

  it("reports a missing token, API errors, and role/flag validation failures", async () => {
    postMock.mockResolvedValueOnce(ok({}));
    render(<InviteForm projectId="project-1" />, { wrapper });
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "builder@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send invitation" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "no link was returned",
    );

    postMock.mockResolvedValueOnce(
      err(400, {
        error: {
          code: "validation_error",
          message: "Invalid",
          details: { email: ["Already invited."] },
          request_id: "r1",
        },
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Send invitation" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Already invited.",
    );

    postMock.mockClear();
    fireEvent.change(screen.getByLabelText("Role"), {
      target: { value: "editor" },
    });
    fireEvent.click(
      screen.getByLabelText("Can view budget (builder/viewer only)"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Send invitation" }));
    expect(
      await screen.findByText(
        "View prices, budget and orders flags are only available for builder and viewer roles.",
      ),
    ).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
  });
});

describe("members and invitations management", () => {
  it("lists members with permission summaries and updates a member role/flags", async () => {
    getMock.mockResolvedValue(
      ok({
        count: 2,
        next: null,
        previous: null,
        results: [ownerMember, builderMember],
      }),
    );
    patchMock.mockResolvedValue(ok(builderMember));

    render(<MembersTable projectId="project-1" canManageMembers />, {
      wrapper,
    });
    expect(await screen.findByText("Olivia Owner")).toBeTruthy();
    expect(screen.getByText("can approve")).toBeTruthy();
    expect(
      screen.getByText("can view prices, can view budget, can view orders"),
    ).toBeTruthy();
    expect(screen.getByText("Never")).toBeTruthy();

    const builderCard = screen
      .getByText("Bob Builder")
      .closest("li") as HTMLElement;
    fireEvent.click(
      within(builderCard).getByRole("button", {
        name: "Change role or permissions",
      }),
    );
    fireEvent.change(
      within(builderCard).getByLabelText("Role for builder@example.com"),
      { target: { value: "viewer" } },
    );
    fireEvent.click(
      within(builderCard).getByRole("button", { name: "Save member changes" }),
    );

    await waitFor(() => expect(patchMock).toHaveBeenCalledTimes(1));
    expect(patchMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/members/{id}/",
    );
    expect(patchMock.mock.calls[0]?.[1]?.body).toMatchObject({
      role: "viewer",
      can_view_prices: true,
      can_view_budget: true,
      can_view_orders: true,
    });
  });

  it("revokes a member through confirmation and shows an action error on failure", async () => {
    getMock.mockResolvedValue(
      ok({
        count: 2,
        next: null,
        previous: null,
        results: [ownerMember, builderMember],
      }),
    );
    postMock.mockResolvedValueOnce(ok(builderMember));

    render(<MembersTable projectId="project-1" canManageMembers />, {
      wrapper,
    });
    await screen.findByText("Bob Builder");
    fireEvent.click(
      screen.getAllByRole("button", { name: "Revoke access" })[0]!,
    );
    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("will immediately lose access");
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Revoke access" }),
    );
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/members/{id}/revoke/",
    );

    postMock.mockResolvedValueOnce(
      err(409, {
        error: {
          code: "conflict",
          message: "Cannot revoke last owner.",
          details: {},
          request_id: "r2",
        },
      }),
    );
    fireEvent.click(
      screen.getAllByRole("button", { name: "Revoke access" })[0]!,
    );
    const dialog2 = await screen.findByRole("dialog");
    fireEvent.click(
      within(dialog2).getByRole("button", { name: "Revoke access" }),
    );
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Cannot revoke last owner.",
    );
  });

  it("hides member controls for read-only viewers and renders loading/error/empty states", async () => {
    getMock.mockResolvedValue(
      ok({ count: 1, next: null, previous: null, results: [ownerMember] }),
    );
    const { unmount } = render(
      <MembersTable projectId="project-1" canManageMembers={false} />,
      { wrapper },
    );
    expect(await screen.findByText("Olivia Owner")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Revoke access" })).toBeNull();
    unmount();

    getMock.mockResolvedValueOnce(
      ok({ count: 0, next: null, previous: null, results: [] }),
    );
    const empty = render(
      <MembersTable projectId="project-1" canManageMembers />,
      { wrapper },
    );
    expect(await screen.findByText("No members yet.")).toBeTruthy();
    empty.unmount();

    getMock.mockResolvedValueOnce(
      err(403, {
        error: {
          code: "forbidden",
          message: "Not allowed",
          details: {},
          request_id: "r3",
        },
      }),
    );
    render(<MembersTable projectId="project-1" canManageMembers />, {
      wrapper,
    });
    expect(await screen.findByText("Not allowed")).toBeTruthy();
  });

  it("lists only pending invitations and revokes them with confirmation/error handling", async () => {
    const invitations = [
      {
        id: "inv-1",
        email: "pending@example.com",
        role: "builder",
        expires_at: "2026-07-01T10:00:00Z",
        accepted_at: null,
        revoked_at: null,
      },
      {
        id: "inv-2",
        email: "accepted@example.com",
        role: "editor",
        expires_at: "2026-07-01T10:00:00Z",
        accepted_at: "2026-01-02T10:00:00Z",
        revoked_at: null,
      },
      {
        id: "inv-3",
        email: "revoked@example.com",
        role: "viewer",
        expires_at: "2026-07-01T10:00:00Z",
        accepted_at: null,
        revoked_at: "2026-01-03T10:00:00Z",
      },
    ];
    getMock.mockResolvedValue(
      ok({ count: 3, next: null, previous: null, results: invitations }),
    );
    postMock.mockResolvedValueOnce(ok(invitations[0]));

    render(<InvitationsList projectId="project-1" canManageMembers />, {
      wrapper,
    });
    expect(await screen.findByText("pending@example.com")).toBeTruthy();
    expect(screen.queryByText("accepted@example.com")).toBeNull();
    expect(screen.queryByText("revoked@example.com")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Revoke invitation" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain(
      "The invitation link for pending@example.com will stop working",
    );
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Revoke invitation" }),
    );
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0]?.[0]).toBe(
      "/api/v1/projects/{project_id}/invitations/{id}/revoke/",
    );

    postMock.mockResolvedValueOnce(
      err(400, {
        error: {
          code: "validation_error",
          message: "Bad",
          details: {},
          request_id: "r4",
        },
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Revoke invitation" }));
    const dialog2 = await screen.findByRole("dialog");
    fireEvent.click(
      within(dialog2).getByRole("button", { name: "Revoke invitation" }),
    );
    expect((await screen.findByRole("alert")).textContent).toContain("Bad");
  });

  it("handles invitation empty states and hides the list when unmanaged", async () => {
    getMock.mockResolvedValue(
      ok({ count: 0, next: null, previous: null, results: [] }),
    );
    const { unmount } = render(
      <InvitationsList projectId="project-1" canManageMembers />,
      { wrapper },
    );
    expect(await screen.findByText("No invitations yet.")).toBeTruthy();
    unmount();

    getMock.mockResolvedValueOnce(
      ok({
        count: 1,
        next: null,
        previous: null,
        results: [
          {
            ...ownerMember,
            accepted_at: "2026-01-01T00:00:00Z",
            revoked_at: null,
          },
        ],
      }),
    );
    const acceptedOnly = render(
      <InvitationsList projectId="project-1" canManageMembers />,
      { wrapper },
    );
    expect(await screen.findByText("No pending invitations.")).toBeTruthy();
    acceptedOnly.unmount();

    getMock.mockReset();
    const managed = render(
      <InvitationsList projectId="project-1" canManageMembers={false} />,
      { wrapper },
    );
    expect(managed.container.innerHTML).toBe("");
    getMock.mockResolvedValueOnce(
      err(500, {
        error: {
          code: "server_error",
          message: "Server exploded",
          details: {},
          request_id: "r5",
        },
      }),
    );
    render(<InvitationsList projectId="project-1" canManageMembers />, {
      wrapper,
    });
    expect(await screen.findByText("Server exploded")).toBeTruthy();
  });

  it("ChangeMemberForm submits, cancels, and surfaces API errors", async () => {
    const onDone = vi.fn();
    patchMock.mockResolvedValueOnce(ok(builderMember));
    const { unmount } = render(
      <ChangeMemberForm
        projectId="project-1"
        member={builderMember}
        onDone={onDone}
      />,
      { wrapper },
    );
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onDone).toHaveBeenCalledTimes(1);

    fireEvent.change(screen.getByLabelText("Role for builder@example.com"), {
      target: { value: "viewer" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Save member changes" }),
    );
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(2));
    expect(patchMock.mock.calls[0]?.[1]?.body).toMatchObject({
      role: "viewer",
    });
    unmount();

    patchMock.mockResolvedValueOnce(
      err(409, {
        error: {
          code: "conflict",
          message: "Last owner cannot be demoted.",
          details: {},
          request_id: "r6",
        },
      }),
    );
    render(<ChangeMemberForm projectId="project-1" member={builderMember} />, {
      wrapper,
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Save member changes" }),
    );
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Last owner cannot be demoted.",
    );

    patchMock.mockRejectedValueOnce(new Error("offline"));
    fireEvent.click(
      screen.getByRole("button", { name: "Save member changes" }),
    );
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toContain(
        "Could not update this member.",
      ),
    );
  });
});

describe("ProjectProvider", () => {
  it("renders the project heading, description and children without shell metadata", async () => {
    getMock.mockResolvedValue(ok(makeProject()));

    render(
      <ProjectProvider>
        <p>Child content</p>
      </ProjectProvider>,
      { wrapper },
    );
    expect(
      await screen.findByRole("heading", { name: "Kitchen renovation" }),
    ).toBeTruthy();
    expect(screen.getByText("Replace the kitchen units")).toBeTruthy();
    expect(screen.getByText("1 Fictional Street")).toBeTruthy();
    expect(screen.getByText("Child content")).toBeTruthy();
    expect(screen.queryByText(/Your role:/)).toBeNull();
    expect(screen.queryByText(/Currency:/)).toBeNull();
    expect(screen.queryByText(/Prices:/)).toBeNull();
    expect(screen.queryByText("Project tools")).toBeNull();
    expect(screen.queryByText("Project menu")).toBeNull();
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
    expect(await screen.findByText(/404 — Not found/)).toBeTruthy();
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
      screen.getByRole("heading", { name: "Danger zone" }),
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
    expect(screen.queryByRole("heading", { name: "Danger zone" })).toBeNull();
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
          "Currency and price basis are locked because prices",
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
  it("renders events including system actors and target ids", async () => {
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
    expect(await screen.findByText(/project\.created/)).toBeTruthy();
    expect(screen.getByText(/owner@example\.com/)).toBeTruthy();
    expect(screen.getByText(/Target: project \(project-1\)/)).toBeTruthy();
    expect(screen.getByText(/membership\.expired_noted/)).toBeTruthy();
    expect(screen.getByText(/System/)).toBeTruthy();
    expect(screen.getByText(/Target: membership$/)).toBeTruthy();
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
    expect(await screen.findByText(/403 — Access denied/)).toBeTruthy();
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
