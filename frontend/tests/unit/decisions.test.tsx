import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ComponentProps, ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock } = vi.hoisted(() => ({ getMock: vi.fn(), postMock: vi.fn() }));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: vi.fn(), DELETE: vi.fn() },
  };
});

import { ToastProvider } from "@/components/ui/toast";
import { AddProvider } from "@/features/capture/add-context";
import { CommentThread } from "@/features/comments";
import { commentSchema } from "@/features/comments/schemas";
import { AlternativeCards, DecisionSection } from "@/features/decisions";
import { proposeDecisionSchema, quantityString } from "@/features/decisions/schemas";

afterEach(() => cleanup());

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset();
});

beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false;
  };
});

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>{children}</ToastProvider>
    </QueryClientProvider>
  );
}

function ok(data: unknown) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

const baseDecision = {
  id: "decision-1",
  project: "project-1",
  requirement: "req-1",
  option: "option-1",
  quantity: "2.000",
  state: "proposed",
  is_exclusive: true,
  proposed_by: "user-1",
  proposed_at: "2026-01-15T00:00:00Z",
  decided_by: null,
  decided_at: null,
  note: "preferred option",
  reason: null,
  supersedes: null,
  created_at: "2026-01-15T00:00:00Z",
  updated_at: "2026-01-15T00:00:00Z",
};

const baseOption = {
  id: "option-1",
  project: "project-1",
  requirement: "req-1",
  is_draft: false,
  name: "Option A",
  status: "candidate",
  allowed_transitions: ["shortlisted", "rejected"],
  created_at: "2026-01-15T00:00:00Z",
  updated_at: "2026-01-15T00:00:00Z",
};

const sharedComment = {
  id: "comment-1",
  project: "project-1",
  requirement: "req-1",
  option: null,
  author: "user-1",
  body: "shared note",
  visibility: "shared",
  created_at: "2026-01-15T00:00:00Z",
  updated_at: "2026-01-15T00:00:00Z",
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
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
          my_membership: { id: "m1", role: "owner", capabilities },
        }),
      );
    }
    if (route.includes("/decisions/")) {
      return Promise.resolve(ok({ count: 1, next: null, previous: null, results: [baseDecision] }));
    }
    if (route.includes("/options/")) {
      return Promise.resolve(ok({ count: 1, next: null, previous: null, results: [baseOption] }));
    }
    if (route.includes("/comments/")) {
      return Promise.resolve(ok({ count: 1, next: null, previous: null, results: [sharedComment] }));
    }
    return Promise.resolve(ok({ count: 0, next: null, previous: null, results: [] }));
  });
  postMock.mockImplementation((path: string) => {
    const route = String(path ?? "");
    if (route.includes("/approve/")) {
      return Promise.resolve(ok({ ...baseDecision, state: "approved" }));
    }
    if (route.includes("/decisions/")) {
      return Promise.resolve(ok(baseDecision));
    }
    if (route.includes("/comments/")) {
      return Promise.resolve(ok(sharedComment));
    }
    return Promise.resolve(ok({}));
  });
}

describe("decision/comment schemas", () => {
  it("quantity is a positive decimal string only", () => {
    expect(quantityString.safeParse("1.5").success).toBe(true);
    expect(quantityString.safeParse("0").success).toBe(false);
    expect(quantityString.safeParse("0.000").success).toBe(false);
    expect(quantityString.safeParse("-1").success).toBe(false);
    expect(quantityString.safeParse("abc").success).toBe(false);
    expect(quantityString.safeParse("1.2345").success).toBe(false);
  });

  it("propose requires an option; comment body is capped at 4000", () => {
    expect(proposeDecisionSchema.safeParse({ option: "", quantity: "1" }).success).toBe(false);
    expect(proposeDecisionSchema.safeParse({ option: "option-1", quantity: "2" }).success).toBe(true);
    expect(commentSchema.safeParse({ body: "x".repeat(4001), visibility: "internal" }).success).toBe(false);
    expect(commentSchema.safeParse({ body: "hello", visibility: "shared" }).success).toBe(true);
  });
});

describe("DecisionSection", () => {
  it("an owner sees a proposal and confirms before approving it", async () => {
    mockApi(["project.view", "internal.view", "decisions.propose", "decisions.approve"]);
    render(<DecisionSection projectId="project-1" requirementId="req-1" />, {
      wrapper,
    });
    expect((await screen.findAllByText(/Option A/)).length).toBeGreaterThan(0);
    expect(screen.getByText("Proposed")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Choose this one" }));
    expect(await screen.findByText(/becomes the choice for this item/)).toBeTruthy();
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Choose this one" }),
    );
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    const approveCall = postMock.mock.calls.find((call) => String(call[0]).includes("/approve/"));
    expect(approveCall).toBeTruthy();
  });

  it("external member fires NO decisions query and sees no section", async () => {
    mockApi(["project.view", "comments.write_shared"]);
    const { container } = render(
      <DecisionSection projectId="project-1" requirementId="req-1" />,
      { wrapper },
    );
    await waitFor(() => expect(getMock).toHaveBeenCalled());
    expect(container.textContent).not.toContain("Decision");
    const decisionCalls = getMock.mock.calls.filter((call) =>
      String(call[0]).includes("/decisions/"),
    );
    expect(decisionCalls).toHaveLength(0);
  });
});

const card = (id: string, name: string, overrides: object = {}) => ({
  id,
  name,
  status: "candidate",
  supplier: { id: "sup-1", name: "Tile Depot" },
  branch: null,
  price: null,
  unpriced: true,
  converted_unit_price: null,
  cover_asset_id: null,
  ...overrides,
});

describe("AlternativeCards", () => {
  type Item = ComponentProps<typeof AlternativeCards>["item"];
  const ALL = [
    "project.view",
    "internal.view",
    "catalog.write",
    "decisions.propose",
    "decisions.approve",
  ];
  const item = {
    id: "req-1",
    name: "Flooring",
    room: "room-1",
    quantity: "18.000",
    unit: "square_metre",
    allow_multiple_selections: false,
    archived_at: null,
    option_counts: { rejected: 1 },
  } as unknown as Item;
  const cards = [
    card("option-1", "Oak", {
      converted_unit_price: "42.5000",
      unpriced: false,
      cover_asset_id: "asset-1",
    }),
    card("option-2", "Slate"),
  ];

  function show(capabilities: string[], given: Item = item, options = cards) {
    mockApi(capabilities);
    const before = getMock.getMockImplementation() as (
      path: string,
      init?: unknown,
    ) => Promise<unknown>;
    getMock.mockImplementation((path: string, init?: unknown) => {
      if (path.includes("/comparison/"))
        return Promise.resolve(ok({ project_currency: "EUR", options }));
      if (path.includes("/decisions/"))
        return Promise.resolve(
          ok({
            count: 1,
            results: [{ ...baseDecision, id: "decision-9", option: "option-1", state: "approved" }],
          }),
        );
      return before(path, init);
    });
    const opened = vi.fn();
    render(
      <AddProvider
        sheet={({ start }) => {
          if (start) opened(start);
          return null;
        }}
      >
        <AlternativeCards projectId="project-1" item={given} kind="flooring" swatch="" />
      </AddProvider>,
      { wrapper },
    );
    return opened;
  }
  const posts = () => postMock.mock.calls.map(([route]) => String(route).split("/").at(-2));

  it("chooses with one tap, for the quantity of the item", async () => {
    show(ALL);
    fireEvent.click(await screen.findByRole("button", { name: "Choose this one: Slate" }));
    await screen.findByText("Slate is chosen.");
    expect(posts()).toEqual(["decisions", "approve"]);
    expect(postMock.mock.calls[0][1].body).toMatchObject({ option: "option-2", quantity: "18" });
  });

  it("only proposes for a member who may not decide", async () => {
    show(ALL.filter((name) => name !== "decisions.approve"));
    fireEvent.click(await screen.findByRole("button", { name: "Propose this one: Slate" }));
    await screen.findByText(/Slate is proposed/);
    expect(posts()).toEqual(["decisions"]);
  });

  it("asks how many where an item may have several", async () => {
    show(ALL, { ...item, allow_multiple_selections: true });
    fireEvent.click(await screen.findByRole("button", { name: "Choose this one: Slate" }));
    const sheet = within(await screen.findByRole("dialog", { name: "Slate" }));
    expect(postMock).not.toHaveBeenCalled();
    fireEvent.change(sheet.getByLabelText("Quantity"), { target: { value: "3" } });
    fireEvent.click(sheet.getByRole("button", { name: "Choose this one" }));
    await waitFor(() => expect(posts()).toEqual(["decisions", "approve"]));
    expect(postMock.mock.calls[0][1].body).toMatchObject({ quantity: "3" });
  });

  it("marks what is chosen, and takes it back", async () => {
    show(ALL, item, [{ ...cards[0], status: "approved" } as (typeof cards)[number], cards[1]]);
    expect(await screen.findByText("Chosen")).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: "Undo the choice of Oak" }));
    await waitFor(() => expect(posts()).toEqual(["revoke"]));
    expect(postMock.mock.calls[0][1].params.path.id).toBe("decision-9");
  });

  it("adds an alternative through the one Add sheet", async () => {
    const opened = show(ALL);
    fireEvent.click(await screen.findByRole("button", { name: "Add alternative" }));
    expect(opened).toHaveBeenCalledWith({ roomId: "room-1", itemId: "req-1" });
    expect(screen.getByRole("link", { name: "Compare" })).toBeTruthy();
    expect(screen.getByText("42.50 EUR")).toBeTruthy();
    expect(screen.getByText("No price yet")).toBeTruthy();
  });

  it("gives someone from outside nothing to press and asks for no decisions", async () => {
    show(["project.view"]);
    await screen.findByRole("link", { name: "Oak" });
    expect(screen.queryAllByRole("button")).toEqual([]);
    expect(
      getMock.mock.calls.filter(([route]) => String(route).includes("/decisions/")),
    ).toEqual([]);
  });
});

describe("CommentThread", () => {
  it("a builder posts shared comments, with nothing to choose", async () => {
    mockApi(["project.view", "comments.write_shared"]);
    render(<CommentThread projectId="project-1" requirementId="req-1" />, { wrapper });
    expect(await screen.findByText("shared note")).toBeTruthy();
    expect(screen.queryByText("Only us")).toBeNull();
    fireEvent.change(screen.getByLabelText("Add a comment"), { target: { value: "Hello" } });
    fireEvent.click(screen.getByText("Post comment"));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls[0]?.[1]?.body.visibility).toBe("shared");
  });

  it("an owner chooses who sees a comment, and it stays internal by default", async () => {
    mockApi(["project.view", "internal.view", "comments.write_shared"]);
    render(<CommentThread projectId="project-1" requirementId="req-1" />, { wrapper });
    expect(await screen.findByText("shared note")).toBeTruthy();
    expect(screen.getByText("Builders and viewers too")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Add a comment"), { target: { value: "Hello" } });
    fireEvent.click(screen.getByText("Post comment"));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls[0]?.[1]?.body.visibility).toBe("internal");
  });
});
