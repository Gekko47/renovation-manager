import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock, patchMock, deleteMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  patchMock: vi.fn(),
  deleteMock: vi.fn(),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: patchMock, DELETE: deleteMock },
  };
});

import * as budgetsApi from "@/features/budgets/api";
import * as commentsApi from "@/features/comments/api";
import * as decisionsApi from "@/features/decisions/api";
import * as importsApi from "@/features/imports/api";
import * as mediaApi from "@/features/media/api";
import * as productsApi from "@/features/products/api";
import * as projectsApi from "@/features/projects/api";
import * as purchasingApi from "@/features/purchasing/api";
import * as requirementsApi from "@/features/requirements/api";
import * as schedulesApi from "@/features/schedules/api";
import * as suppliersApi from "@/features/suppliers/api";
import * as visitsApi from "@/features/visits/api";
import { ApiError } from "@/lib/api/client";

const calls: Record<"GET" | "POST" | "PATCH" | "DELETE", ReturnType<typeof vi.fn>> = {
  GET: getMock,
  POST: postMock,
  PATCH: patchMock,
  DELETE: deleteMock,
};

const sentinel = { ok: true };
const defaultExpected = Symbol("defaultExpected");
const undefinedExpected = Symbol("undefinedExpected");

function ok(data: unknown = sentinel) {
  return { data, error: undefined, response: { ok: true, status: 200 } };
}

function errBody(status: number, body: unknown) {
  return { data: undefined, error: body, response: { ok: false, status } };
}

function resetMocks() {
  for (const mock of Object.values(calls)) {
    mock.mockReset();
    mock.mockResolvedValue(ok());
  }
}

async function expectRoute<T>(
  method: "GET" | "POST" | "PATCH" | "DELETE",
  path: string,
  promise: Promise<T>,
  check?: (init: Record<string, unknown>) => void,
  expected: unknown = defaultExpected,
) {
  const result = await promise;
  const resolvedExpected =
    expected === undefinedExpected ? undefined : expected === defaultExpected ? sentinel : expected;
  expect(result).toEqual(resolvedExpected);
  const mock = calls[method];
  const last = mock.mock.calls.at(-1) as [string, Record<string, unknown>?];
  expect(last[0]).toBe(path);
  if (check) check(last[1] ?? {});
}

beforeEach(resetMocks);
afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
});

describe("projects API wrappers and helpers", () => {
  it("calls every project/member/invitation/audit endpoint with typed params", async () => {
    await expectRoute("GET", "/api/v1/projects/", projectsApi.listProjects());
    await expectRoute("POST", "/api/v1/projects/", projectsApi.createProject({} as never), (init) => {
      expect(init.body).toEqual({});
    });
    await expectRoute("GET", "/api/v1/projects/{id}/", projectsApi.getProject("p1"), (init) => {
      expect(init.params).toEqual({ path: { id: "p1" } });
    });
    await expectRoute("PATCH", "/api/v1/projects/{id}/", projectsApi.updateProject("p1", {} as never), (init) => {
      expect(init.params).toEqual({ path: { id: "p1" } });
    });
    await expectRoute("POST", "/api/v1/projects/{id}/archive/", projectsApi.archiveProject("p1"));
    await expectRoute("POST", "/api/v1/projects/{id}/restore/", projectsApi.restoreProject("p1"));
    await expectRoute("GET", "/api/v1/projects/{project_id}/members/", projectsApi.listMembers("p1"));
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/members/{id}/",
      projectsApi.updateMember("p1", "m1", {} as never),
      (init) => expect(init.params).toEqual({ path: { project_id: "p1", id: "m1" } }),
    );
    await expectRoute("POST", "/api/v1/projects/{project_id}/members/{id}/revoke/", projectsApi.revokeMember("p1", "m1"));
    await expectRoute("GET", "/api/v1/projects/{project_id}/invitations/", projectsApi.listInvitations("p1"));
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/invitations/",
      projectsApi.createInvitation("p1", {} as never),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/invitations/{id}/revoke/",
      projectsApi.revokeInvitation("p1", "i1"),
    );
    await expectRoute("GET", "/api/v1/projects/{project_id}/audit-events/", projectsApi.listAuditEvents("p1"));
    await expectRoute("GET", "/api/v1/invitations/{token}/", projectsApi.getInvitationPreview("tok"));
    await expectRoute("POST", "/api/v1/invitations/{token}/accept/", projectsApi.acceptInvitation("tok", {} as never), (init) => {
      expect(init.params).toEqual({ path: { token: "tok" } });
    });
  });

  it("derives membership capabilities and error messages safely", () => {
    const membership = { id: "m1", role: "owner", capabilities: ["project.view", "audit.view"] } as never;
    const project = { my_membership: membership } as never;
    expect(projectsApi.getMyMembership(null)).toBeNull();
    expect(projectsApi.getMyMembership(project)).toBe(membership);
    expect(projectsApi.hasCapability(membership, "audit.view")).toBe(true);
    expect(projectsApi.hasCapability(membership, "budget.view")).toBe(false);
    expect(projectsApi.hasCapability(null, "audit.view")).toBe(false);
    expect(projectsApi.projectCapabilities(project)).toEqual(["project.view", "audit.view"]);
    expect(projectsApi.projectCapabilities(null)).toEqual([]);

    const throttle = new ApiError(429, { code: "throttled", message: "Slow down", details: {}, request_id: "r1" });
    expect(projectsApi.apiErrorMessage(throttle, "Fallback")).toBe("Too many attempts. Please try again later.");
    const fieldError = new ApiError(400, {
      code: "validation_error",
      message: "Invalid",
      details: { name: ["Name is required."] },
      request_id: "r2",
    });
    expect(projectsApi.apiErrorMessage(fieldError, "Fallback")).toBe("Name is required.");
    const plain = new ApiError(400, { code: "bad", message: "Plain message", details: {}, request_id: "r3" });
    expect(projectsApi.apiErrorMessage(plain, "Fallback")).toBe("Plain message");
    expect(projectsApi.apiErrorMessage(new Error("other"), "Fallback")).toBe("Fallback");
  });
});

describe("requirements API wrappers", () => {
  it("calls dashboard, category and room endpoints", async () => {
    await expectRoute("GET", "/api/v1/projects/{project_id}/dashboard/", requirementsApi.getDashboard("p1"));
    await expectRoute("GET", "/api/v1/projects/{project_id}/categories/", requirementsApi.listCategories("p1"), (init) =>
      expect(init.params).toEqual({ path: { project_id: "p1" }, query: { archived: false } }),
    );
    await expectRoute("POST", "/api/v1/projects/{project_id}/categories/", requirementsApi.createCategory("p1", {} as never));
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/categories/{id}/",
      requirementsApi.updateCategory("p1", "c1", {} as never),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/categories/{id}/archive/",
      requirementsApi.archiveCategory("p1", "c1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/categories/{id}/restore/",
      requirementsApi.restoreCategory("p1", "c1"),
    );
    await expectRoute("GET", "/api/v1/projects/{project_id}/rooms/", requirementsApi.listRooms("p1", true), (init) =>
      expect(init.params).toEqual({ path: { project_id: "p1" }, query: { archived: true } }),
    );
    await expectRoute("GET", "/api/v1/projects/{project_id}/rooms/{id}/", requirementsApi.getRoom("p1", "r1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/rooms/", requirementsApi.createRoom("p1", {} as never));
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/rooms/{id}/",
      requirementsApi.updateRoom("p1", "r1", {} as never),
    );
    await expectRoute("POST", "/api/v1/projects/{project_id}/rooms/{id}/archive/", requirementsApi.archiveRoom("p1", "r1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/rooms/{id}/restore/", requirementsApi.restoreRoom("p1", "r1"));
  });

  it("calls requirement lifecycle endpoints and accepts both history shapes", async () => {
    await expectRoute("GET", "/api/v1/projects/{project_id}/requirements/", requirementsApi.listRequirements("p1", { status: "approved" }), (init) =>
      expect(init.params).toEqual({ path: { project_id: "p1" }, query: { status: "approved" } }),
    );
    await expectRoute("GET", "/api/v1/projects/{project_id}/requirements/{id}/", requirementsApi.getRequirement("p1", "r1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/requirements/", requirementsApi.createRequirement("p1", {} as never));
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/requirements/{id}/",
      requirementsApi.updateRequirement("p1", "r1", {} as never),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/requirements/{id}/archive/",
      requirementsApi.archiveRequirement("p1", "r1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/requirements/{id}/restore/",
      requirementsApi.restoreRequirement("p1", "r1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/requirements/{id}/transition/",
      requirementsApi.transitionRequirement("p1", "r1", {} as never),
    );

    getMock.mockResolvedValueOnce(ok([{ id: "h1" }]));
    expect(await requirementsApi.getRequirementHistory("p1", "r1")).toEqual([{ id: "h1" }]);
    getMock.mockResolvedValueOnce(ok({ results: [{ id: "h2" }] }));
    expect(await requirementsApi.getRequirementHistory("p1", "r1")).toEqual([{ id: "h2" }]);
  });
});

describe("media API wrappers", () => {
  it("calls asset endpoints and helper URL/type utilities", async () => {
    expect(mediaApi.contentUrl("p1", "a1")).toBe("/api/v1/projects/p1/assets/a1/content/?variant=original");
    expect(mediaApi.contentUrl("p1", "a1", "thumb", true)).toBe(
      "/api/v1/projects/p1/assets/a1/content/?variant=thumb&download=1",
    );
    expect(mediaApi.isImageAsset({ content_type: "image/jpeg" } as never)).toBe(true);
    expect(mediaApi.isImageAsset({ content_type: "application/pdf" } as never)).toBe(false);
    expect(
      mediaApi.assetLinksForTarget(
        {
          links: [
            { id: "l1", target_type: "room", target_id: "r1" },
            { id: "l2", target_type: "room", target_id: "r2" },
          ],
        } as never,
        "room",
        "r1",
      ),
    ).toEqual([{ id: "l1", target_type: "room", target_id: "r1" }]);

    await expectRoute("GET", "/api/v1/projects/{project_id}/assets/", mediaApi.listAssets("p1", { unassigned: true }), (init) =>
      expect(init.params).toEqual({ path: { project_id: "p1" }, query: { unassigned: true } }),
    );
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/assets/{id}/",
      mediaApi.updateAsset("p1", "a1", {} as never),
    );
    await expectRoute("POST", "/api/v1/projects/{project_id}/assets/{id}/share/", mediaApi.shareAsset("p1", "a1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/assets/{id}/unshare/", mediaApi.unshareAsset("p1", "a1"));
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/assets/{id}/links/",
      mediaApi.createAssetLink("p1", "a1", {} as never),
    );
    await expectRoute(
      "DELETE",
      "/api/v1/projects/{project_id}/assets/{id}/links/{link_id}/",
      mediaApi.deleteAssetLink("p1", "a1", "l1"),
      undefined,
      undefinedExpected,
    );
    await expectRoute(
      "DELETE",
      "/api/v1/projects/{project_id}/assets/{id}/",
      mediaApi.deleteAsset("p1", "a1"),
      undefined,
      undefinedExpected,
    );
  });

  it("uploads via XHR with CSRF header, progress events and envelope/network errors", async () => {
    class FakeXHR {
      static last: FakeXHR | null = null;
      method = "";
      url = "";
      withCredentials = false;
      headers: Record<string, string> = {};
      upload: { onprogress?: (event: { lengthComputable: boolean; loaded: number; total: number }) => void } = {};
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      status = 201;
      responseText = '{"id":"a1"}';
      sent: unknown = null;
      open(method: string, url: string) {
        this.method = method;
        this.url = url;
      }
      setRequestHeader(name: string, value: string) {
        this.headers[name] = value;
      }
      send(body: unknown) {
        this.sent = body;
        FakeXHR.last = this;
      }
    }
    vi.stubGlobal("XMLHttpRequest", FakeXHR as never);
    document.cookie = "csrftoken=csrf-123";

    const onProgress = vi.fn();
    const file = new File(["fake"], "photo.jpg", { type: "image/jpeg" });
    const promise = mediaApi.uploadAssetXhr(
      "p1",
      file,
      { kind: "photo", label: "Photo", caption: "Cap", visibility: "shared", link_type: "room", link_id: "r1" },
      onProgress,
    );
    const xhr = FakeXHR.last as FakeXHR;
    expect(xhr.method).toBe("POST");
    expect(xhr.url).toBe("/api/v1/projects/p1/assets/");
    expect(xhr.headers["X-CSRFToken"]).toBe("csrf-123");
    expect(xhr.withCredentials).toBe(true);
    const sent = xhr.sent as FormData;
    expect(sent.get("label")).toBe("Photo");
    expect(sent.get("caption")).toBe("Cap");
    expect(sent.get("visibility")).toBe("shared");
    expect(sent.get("link_type")).toBe("room");
    expect(sent.get("link_id")).toBe("r1");
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 });
    expect(onProgress).toHaveBeenCalledWith(50);
    xhr.onload?.();
    expect(await promise).toEqual({ id: "a1" });

    document.cookie = "csrftoken=csrf-123";
    const failedPromise = mediaApi.uploadAssetXhr("p1", file, { kind: "photo", label: "Bad" });
    const failedXhr = FakeXHR.last as FakeXHR;
    failedXhr.status = 400;
    failedXhr.responseText = JSON.stringify({ error: { code: "validation_error", message: "Bad file", details: {} } });
    failedXhr.onload?.();
    await expect(failedPromise).rejects.toThrow("Bad file");

    document.cookie = "csrftoken=csrf-123";
    const networkPromise = mediaApi.uploadAssetXhr("p1", file, { kind: "photo", label: "Network" });
    (FakeXHR.last as FakeXHR).onerror?.();
    await expect(networkPromise).rejects.toThrow("Upload failed. Check your connection and try again.");
  });

  it("bootstraps a CSRF cookie before uploading when none is present", async () => {
    class FakeXHR {
      static last: FakeXHR | null = null;
      upload: { onprogress?: (event: { lengthComputable: boolean; loaded: number; total: number }) => void } = {};
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      status = 201;
      responseText = '{"id":"a2"}';
      headers: Record<string, string> = {};
      open() {}
      setRequestHeader(name: string, value: string) {
        this.headers[name] = value;
      }
      send() {
        FakeXHR.last = this;
      }
    }
    vi.stubGlobal("XMLHttpRequest", FakeXHR as never);
    const fetchMock = vi.fn().mockImplementation(async () => {
      document.cookie = "csrftoken=boot-456";
      return new Response(null, { status: 204 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const promise = mediaApi.uploadAssetXhr("p1", new File(["x"], "a.jpg"), { kind: "photo", label: "A" });
    await vi.waitFor(() => expect(FakeXHR.last).not.toBeNull());
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/auth/csrf/", { credentials: "include" });
    expect(FakeXHR.last?.headers["X-CSRFToken"]).toBe("boot-456");
    FakeXHR.last?.onload?.();
    expect(await promise).toEqual({ id: "a2" });
  });
});

describe("purchasing API wrappers", () => {
  it("calls order and delivery endpoints", async () => {
    await expectRoute("GET", "/api/v1/projects/{project_id}/purchase-orders/", purchasingApi.listOrders("p1"));
    await expectRoute("GET", "/api/v1/projects/{project_id}/purchase-orders/{id}/", purchasingApi.getOrder("p1", "o1"));
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/purchase-orders/",
      purchasingApi.createOrder("p1", {} as never, "key-1"),
      (init) => expect(init.headers).toEqual({ "Idempotency-Key": "key-1" }),
    );
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/purchase-orders/{id}/",
      purchasingApi.updateOrder("p1", "o1", {} as never),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/purchase-orders/{id}/lines/",
      purchasingApi.addOrderLine("p1", "o1", {} as never),
    );
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/purchase-orders/{id}/lines/{line_id}/",
      purchasingApi.updateOrderLine("p1", "o1", "l1", {} as never),
    );
    await expectRoute(
      "DELETE",
      "/api/v1/projects/{project_id}/purchase-orders/{id}/lines/{line_id}/",
      purchasingApi.removeOrderLine("p1", "o1", "l1"),
      undefined,
      undefinedExpected,
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/purchase-orders/{id}/place/",
      purchasingApi.placeOrder("p1", "o1", "key-2"),
      (init) => expect(init.headers).toEqual({ "Idempotency-Key": "key-2" }),
    );
    await expectRoute("POST", "/api/v1/projects/{project_id}/purchase-orders/{id}/cancel/", purchasingApi.cancelOrder("p1", "o1"));

    getMock.mockResolvedValueOnce(ok([{ id: "ai1" }]));
    expect(await purchasingApi.listApprovedItems("p1")).toEqual([{ id: "ai1" }]);
    getMock.mockResolvedValueOnce(ok({ results: [{ id: "ai2" }] }));
    expect(await purchasingApi.listApprovedItems("p1")).toEqual([{ id: "ai2" }]);

    await expectRoute("GET", "/api/v1/projects/{project_id}/deliveries/", purchasingApi.listDeliveries("p1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/deliveries/", purchasingApi.createDelivery("p1", {} as never));
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/deliveries/{id}/receive/",
      purchasingApi.receiveDelivery("p1", "d1", {} as never),
    );
    await expectRoute("POST", "/api/v1/projects/{project_id}/deliveries/{id}/cancel/", purchasingApi.cancelDelivery("p1", "d1"));
  });
});

describe("budgets, schedules, decisions, suppliers, visits, comments, products and imports APIs", () => {
  it("calls budgets and schedules endpoints and builds export URLs", async () => {
    await expectRoute("GET", "/api/v1/projects/{project_id}/budget/", budgetsApi.getBudgetSummary("p1"));
    await expectRoute("GET", "/api/v1/projects/{project_id}/budget/allocations/", budgetsApi.listAllocations("p1", { limit: 10 }), (init) =>
      expect(init.params).toEqual({ path: { project_id: "p1" }, query: { limit: 10 } }),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/budget/allocations/",
      budgetsApi.createAllocation("p1", {} as never),
    );
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/budget/allocations/{id}/",
      budgetsApi.updateAllocation("p1", "a1", {} as never),
    );

    await expectRoute("GET", "/api/v1/projects/{project_id}/schedule-revisions/", schedulesApi.listRevisions("p1"));
    await expectRoute("GET", "/api/v1/projects/{project_id}/schedule-revisions/{id}/", schedulesApi.getRevision("p1", "rev1"));
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/schedule-revisions/",
      schedulesApi.issueRevision("p1", {} as never, "rev-key"),
      (init) => expect(init.headers).toEqual({ "Idempotency-Key": "rev-key" }),
    );
    expect(schedulesApi.revisionPdfUrl("p1", "rev1")).toBe("/api/v1/projects/p1/schedule-revisions/rev1/pdf/");
    expect(schedulesApi.revisionCsvUrl("p1", "rev1")).toBe("/api/v1/projects/p1/schedule-revisions/rev1/csv/");
    expect(schedulesApi.reportUrl("p1", "budget-summary")).toBe("/api/v1/projects/p1/reports/budget-summary.csv");
    expect(schedulesApi.reportUrl("p1", "comparison", "r1")).toBe(
      "/api/v1/projects/p1/reports/comparison.csv?requirement=r1",
    );
  });

  it("calls decisions, comments and visits endpoints", async () => {
    await expectRoute(
      "GET",
      "/api/v1/projects/{project_id}/requirements/{requirement_id}/decisions/",
      decisionsApi.listDecisions("p1", "r1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/requirements/{requirement_id}/decisions/",
      decisionsApi.createDecision("p1", "r1", {} as never),
    );
    await expectRoute("POST", "/api/v1/projects/{project_id}/decisions/{id}/approve/", decisionsApi.approveDecision("p1", "d1"));
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/decisions/{id}/decline/",
      decisionsApi.declineDecision("p1", "d1", {} as never),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/decisions/{id}/revoke/",
      decisionsApi.revokeDecision("p1", "d1", {} as never),
    );

    await expectRoute("GET", "/api/v1/projects/{project_id}/comments/", commentsApi.listComments("p1", { requirement: "r1" }));
    await expectRoute("POST", "/api/v1/projects/{project_id}/comments/", commentsApi.createComment("p1", {} as never));

    await expectRoute("GET", "/api/v1/projects/{project_id}/visits/", visitsApi.listVisits("p1", { supplier: "s1" }));
    await expectRoute("GET", "/api/v1/projects/{project_id}/visits/{id}/", visitsApi.getVisit("p1", "v1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/visits/", visitsApi.createVisit("p1", {} as never));
    await expectRoute("PATCH", "/api/v1/projects/{project_id}/visits/{id}/", visitsApi.updateVisit("p1", "v1", {} as never));
    await expectRoute("POST", "/api/v1/projects/{project_id}/visits/{id}/archive/", visitsApi.archiveVisit("p1", "v1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/visits/{id}/restore/", visitsApi.restoreVisit("p1", "v1"));
    await expectRoute(
      "GET",
      "/api/v1/projects/{project_id}/visits/{visit_id}/actions/",
      visitsApi.listVisitActions("p1", "v1"),
    );
    await expectRoute(
      "GET",
      "/api/v1/projects/{project_id}/visits/{visit_id}/actions/{id}/",
      visitsApi.getVisitAction("p1", "v1", "a1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/visits/{visit_id}/actions/",
      visitsApi.createVisitAction("p1", "v1", {} as never),
    );
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/visits/{visit_id}/actions/{id}/",
      visitsApi.updateVisitAction("p1", "v1", "a1", {} as never),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/visits/{visit_id}/actions/{id}/complete/",
      visitsApi.completeVisitAction("p1", "v1", "a1"),
    );
  });

  it("calls supplier, product and import endpoints", async () => {
    await expectRoute("GET", "/api/v1/projects/{project_id}/suppliers/", suppliersApi.listSuppliers("p1", { search: "acme" }));
    await expectRoute("GET", "/api/v1/projects/{project_id}/suppliers/{id}/", suppliersApi.getSupplier("p1", "s1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/suppliers/", suppliersApi.createSupplier("p1", {} as never));
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/suppliers/{id}/",
      suppliersApi.updateSupplier("p1", "s1", {} as never),
    );
    await expectRoute("POST", "/api/v1/projects/{project_id}/suppliers/{id}/archive/", suppliersApi.archiveSupplier("p1", "s1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/suppliers/{id}/restore/", suppliersApi.restoreSupplier("p1", "s1"));
    await expectRoute(
      "GET",
      "/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/",
      suppliersApi.listBranches("p1", "s1", { archived: false }),
    );
    await expectRoute(
      "GET",
      "/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/{id}/",
      suppliersApi.getBranch("p1", "s1", "b1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/",
      suppliersApi.createBranch("p1", "s1", {} as never),
    );
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/{id}/",
      suppliersApi.updateBranch("p1", "s1", "b1", {} as never),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/{id}/archive/",
      suppliersApi.archiveBranch("p1", "s1", "b1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/{id}/restore/",
      suppliersApi.restoreBranch("p1", "s1", "b1"),
    );

    await expectRoute("GET", "/api/v1/projects/{project_id}/options/", productsApi.listOptions("p1", { is_draft: true }));
    await expectRoute("GET", "/api/v1/projects/{project_id}/options/{id}/", productsApi.getOption("p1", "o1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/options/", productsApi.createOption("p1", {} as never));
    await expectRoute("PATCH", "/api/v1/projects/{project_id}/options/{id}/", productsApi.updateOption("p1", "o1", {} as never));
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/options/{id}/complete/",
      productsApi.completeOption("p1", "o1", {} as never),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/options/{id}/status/",
      productsApi.changeOptionStatus("p1", "o1", {} as never),
    );
    await expectRoute("POST", "/api/v1/projects/{project_id}/options/{id}/archive/", productsApi.archiveOption("p1", "o1"));
    await expectRoute("POST", "/api/v1/projects/{project_id}/options/{id}/restore/", productsApi.restoreOption("p1", "o1"));
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/options/{id}/preferred-offer/",
      productsApi.setPreferredOffer("p1", "o1", {} as never),
    );
    await expectRoute(
      "GET",
      "/api/v1/projects/{project_id}/options/{option_id}/offers/",
      productsApi.listOffers("p1", "o1", { supplier: "s1" }),
    );
    await expectRoute(
      "GET",
      "/api/v1/projects/{project_id}/options/{option_id}/offers/{id}/",
      productsApi.getOffer("p1", "o1", "of1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/options/{option_id}/offers/",
      productsApi.createOffer("p1", "o1", {} as never),
    );
    await expectRoute(
      "PATCH",
      "/api/v1/projects/{project_id}/options/{option_id}/offers/{id}/",
      productsApi.updateOffer("p1", "o1", "of1", {} as never),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/options/{option_id}/offers/{id}/archive/",
      productsApi.archiveOffer("p1", "o1", "of1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/options/{option_id}/offers/{id}/restore/",
      productsApi.restoreOffer("p1", "o1", "of1"),
    );
    await expectRoute(
      "GET",
      "/api/v1/projects/{project_id}/options/{option_id}/offers/{offer_id}/prices/",
      productsApi.listOfferPrices("p1", "o1", "of1"),
    );
    await expectRoute(
      "POST",
      "/api/v1/projects/{project_id}/options/{option_id}/offers/{offer_id}/prices/",
      productsApi.createOfferPrice("p1", "o1", "of1", {} as never),
    );
    await expectRoute(
      "GET",
      "/api/v1/projects/{project_id}/requirements/{id}/comparison/",
      productsApi.getComparison("p1", "r1"),
      (init) => expect(init.params).toEqual({ path: { project_id: "p1", id: "r1" }, query: undefined }),
    );
    getMock.mockResolvedValueOnce(ok());
    await productsApi.getComparison("p1", "r1", true);
    expect(getMock).toHaveBeenLastCalledWith(
      "/api/v1/projects/{project_id}/requirements/{id}/comparison/",
      { params: { path: { project_id: "p1", id: "r1" }, query: { include_rejected: true } } },
    );

    await expectRoute("POST", "/api/v1/projects/{project_id}/imports/", importsApi.createImportJob("p1", {} as never));
    await expectRoute("GET", "/api/v1/projects/{project_id}/imports/{id}/", importsApi.getImportJob("p1", "j1"));
  });
});

describe("unwrap error envelopes", () => {
  it("throws ApiError for error payloads and non-ok responses", async () => {
    const { unwrap } = await import("@/lib/api/client");
    getMock.mockResolvedValueOnce(errBody(400, { error: { code: "validation_error", message: "Bad input", details: {}, request_id: "r1" } }));
    await expect(unwrap(projectsApi.listProjects() as never)).rejects.toMatchObject({
      status: 400,
      code: "validation_error",
      message: "Bad input",
    });

    getMock.mockResolvedValueOnce({ data: undefined, error: null, response: { ok: false, status: 500 } });
    await expect(unwrap(projectsApi.listProjects() as never)).rejects.toMatchObject({ status: 500, code: "server_error" });
  });
});
