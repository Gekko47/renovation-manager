import fs from "node:fs";
import path from "node:path";

import { expect, test, type Locator, type Page } from "@playwright/test";

import routeTable from "../../src/lib/route-table.json";

// U0-T1 visual baseline (UX implementation plan Phase U0): capture all 30
// route shapes in frontend/src/lib/route-table.json at the plan's phone and
// desktop review viewports. Fixtures use deterministic names (a focused run
// reuses them across reruns, and the full e2e suite runs on a fresh stack in
// CI). Dynamic values (dates/times, UUIDs, generated invitation tokens and
// timestamped fixtures from other specs) are masked before each capture.
//
// Artifacts: frontend/test-results/visual-baseline/<viewport>/<route>.png
// (uploaded by the CI e2e job). To refresh the small approved reference set
// under docs/ux/baseline/, run with VISUAL_BASELINE_UPDATE_REFERENCE=1.
// Use the second seeded user (`E2E_SPA_EMAIL`) because auth.spec.ts enables
// MFA on `E2E_EMAIL` and sorts before this file alphabetically.
const EMAIL = process.env.E2E_SPA_EMAIL ?? "spa@example.com";
const PASSWORD = process.env.E2E_SPA_PASSWORD ?? "spa-password-12345";

const PROJECT_NAME = "Visual Baseline Project";
const ROOM_NAME = "Kitchen";
const SUPPLIER_NAME = "Sample Tile Store";
const REQUIREMENT_NAME = "Wall tiles";
const OPTION_NAME = "Metro 600";
const VISIT_NOTES = "Fictional baseline visit";
const VISIT_DATE = "2026-01-15";
const OFFER_AMOUNT = "24.9000";
const OFFER_CURRENCY = "EUR";
const ORDER_PRICE = "10.0000";
const REVISION_TITLE = "Visual baseline schedule";
const INVITE_EMAIL = "visual-baseline-invite@example.com";

const VIEWPORTS = [
  { name: "390x844", width: 390, height: 844 },
  { name: "1440x900", width: 1440, height: 900 },
] as const;

// Small approved reference set committed under docs/ux/baseline/ (both viewports).
const REFERENCE_ROUTE_SLUGS = new Set([
  "login",
  "projects",
  "rooms",
  "project-capture",
]);

const MASK_ATTRIBUTE = "data-visual-baseline-mask";
const MASK_COLOR = "#c9ced4";

type RouteCase = {
  shape: string;
  slug: string;
  name: string;
  path: string;
  ready: (page: Page) => Promise<void>;
};

type ListResponse<T> = {
  count?: number;
  next?: string | null;
  results: T[];
};

type IdName = { id: string; name: string; archived_at?: string | null };
type ProjectRef = IdName & {
  currency?: string | null;
  price_basis?: string | null;
};
type RequirementRef = IdName & { room?: string | null; category?: string };
type OptionRef = IdName & { requirement?: string | null; status?: string };
type OfferRef = { id: string; supplier: string; archived_at?: string | null };
type PriceRef = { id: string; captured_on: string };
type VisitRef = {
  id: string;
  supplier: string;
  visited_on: string;
  internal_notes?: string;
};
type DecisionRef = { id: string; option: string; state: string };
type OrderRef = { id: string; reference: string };
type RevisionRef = { id: string; number: number; title: string };
type InvitationRef = { id: string; invitation_token: string };

type Fixtures = {
  projectId: string;
  roomId: string;
  requirementId: string;
  supplierId: string;
  optionId: string;
  visitId: string;
  orderId: string;
  orderReference: string;
  revisionId: string;
  revisionNumber: number;
  invitationToken: string;
};

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects/);
}

async function apiRequest<T>(
  page: Page,
  method: "GET" | "POST" | "PATCH" | "DELETE",
  requestPath: string,
  body?: unknown,
  headers: Record<string, string> = {},
): Promise<T> {
  return page.evaluate(
    async ({ method, path: pathArg, body: payload, headers: extra }) => {
      const cookie = document.cookie
        .split(";")
        .map((part) => part.trim())
        .find((part) => part.startsWith("csrftoken="));
      const csrf = cookie
        ? decodeURIComponent(cookie.split("=").slice(1).join("="))
        : "";
      const requestHeaders: Record<string, string> = { ...extra };
      if (csrf) requestHeaders["X-CSRFToken"] = csrf;
      if (payload !== undefined)
        requestHeaders["Content-Type"] = "application/json";
      const init: RequestInit = {
        method,
        credentials: "include",
        headers: requestHeaders,
      };
      if (payload !== undefined) init.body = JSON.stringify(payload);
      const response = await fetch(pathArg, init);
      const text = await response.text();
      let parsed: unknown = null;
      try {
        parsed = text ? JSON.parse(text) : null;
      } catch {
        parsed = text;
      }
      if (!response.ok) {
        throw new Error(
          `${method} ${pathArg} failed (${response.status}): ${text}`,
        );
      }
      return parsed;
    },
    {
      method,
      path: requestPath,
      body,
      headers,
    },
  ) as Promise<T>;
}

async function listAll<T>(page: Page, requestPath: string): Promise<T[]> {
  const results: T[] = [];
  let next: string | null | undefined = `${requestPath}${
    requestPath.includes("?") ? "&" : "?"
  }limit=200`;
  while (next) {
    const data: ListResponse<T> = await apiRequest<ListResponse<T>>(
      page,
      "GET",
      next,
    );
    results.push(...data.results);
    next = data.next ?? null;
  }
  return results;
}

async function ensureFixtures(page: Page): Promise<Fixtures> {
  // Reuse deterministic fixtures when present so reruns stay stable; create
  // them on a fresh stack (and in CI).
  const projects = await listAll<ProjectRef>(page, "/api/v1/projects/");
  let project = projects.find((item) => item.name === PROJECT_NAME);
  if (!project) {
    project = await apiRequest<ProjectRef>(page, "POST", "/api/v1/projects/", {
      name: PROJECT_NAME,
      description: "Fictional baseline project for U0 visual review",
      address: "1 Fictional Row, Dublin",
      currency: OFFER_CURRENCY,
      price_basis: "inclusive",
      default_tax_rate: "20.00",
      timezone: "Europe/Dublin",
    });
  }
  const projectId = project.id;

  const categories = await listAll<IdName>(
    page,
    `/api/v1/projects/${projectId}/categories/`,
  );
  const category =
    categories.find((item) => item.name === "Flooring" && !item.archived_at) ??
    categories.find((item) => !item.archived_at);
  expect(category, "seeded categories should exist").toBeTruthy();
  const categoryId = category!.id;

  const rooms = await listAll<IdName>(
    page,
    `/api/v1/projects/${projectId}/rooms/`,
  );
  let room = rooms.find((item) => item.name === ROOM_NAME && !item.archived_at);
  if (!room) {
    room = await apiRequest<IdName>(
      page,
      "POST",
      `/api/v1/projects/${projectId}/rooms/`,
      {
        name: ROOM_NAME,
        room_type: "kitchen",
        description: "Fictional baseline kitchen",
      },
    );
  }
  const roomId = room.id;

  const suppliers = await listAll<IdName>(
    page,
    `/api/v1/projects/${projectId}/suppliers/`,
  );
  let supplier = suppliers.find(
    (item) => item.name === SUPPLIER_NAME && !item.archived_at,
  );
  if (!supplier) {
    supplier = await apiRequest<IdName>(
      page,
      "POST",
      `/api/v1/projects/${projectId}/suppliers/`,
      {
        name: SUPPLIER_NAME,
        supplier_type: "retailer",
        phone: "01 555 0100",
        email: "sample-store@example.com",
        internal_notes: "Fictional baseline store",
      },
    );
  }
  const supplierId = supplier.id;

  const requirements = await listAll<RequirementRef>(
    page,
    `/api/v1/projects/${projectId}/requirements/`,
  );
  let requirement = requirements.find(
    (item) => item.name === REQUIREMENT_NAME && !item.archived_at,
  );
  if (!requirement) {
    requirement = await apiRequest<RequirementRef>(
      page,
      "POST",
      `/api/v1/projects/${projectId}/requirements/`,
      {
        name: REQUIREMENT_NAME,
        category: categoryId,
        room: roomId,
        quantity: "1",
        unit: "each",
        priority: "normal",
        description: "Fictional wall tiles",
      },
    );
  }
  const requirementId = requirement.id;

  const options = await listAll<OptionRef>(
    page,
    `/api/v1/projects/${projectId}/options/?requirement=${requirementId}`,
  );
  let option = options.find(
    (item) => item.name === OPTION_NAME && !item.archived_at,
  );
  if (!option) {
    option = await apiRequest<OptionRef>(
      page,
      "POST",
      `/api/v1/projects/${projectId}/options/`,
      {
        requirement: requirementId,
        name: OPTION_NAME,
        manufacturer: "Fictional Ceramics",
        model_number: "MT-600",
        description: "Fictional glazed wall tile",
      },
    );
  }
  const optionId = option.id;

  const offers = await listAll<OfferRef>(
    page,
    `/api/v1/projects/${projectId}/options/${optionId}/offers/`,
  );
  let offer = offers.find(
    (item) => item.supplier === supplierId && !item.archived_at,
  );
  if (!offer) {
    offer = await apiRequest<OfferRef>(
      page,
      "POST",
      `/api/v1/projects/${projectId}/options/${optionId}/offers/`,
      {
        supplier: supplierId,
        availability: "in_stock",
        lead_time_days: 3,
        internal_notes: "Fictional baseline offer",
      },
    );
  }
  const offerId = offer.id;

  const prices = await listAll<PriceRef>(
    page,
    `/api/v1/projects/${projectId}/options/${optionId}/offers/${offerId}/prices/`,
  );
  if (prices.length === 0) {
    await apiRequest<PriceRef>(
      page,
      "POST",
      `/api/v1/projects/${projectId}/options/${optionId}/offers/${offerId}/prices/`,
      {
        amount: OFFER_AMOUNT,
        currency: OFFER_CURRENCY,
        tax_basis: "inclusive",
        tax_rate: null,
        captured_on: VISIT_DATE,
        valid_until: null,
        source: "manual",
        source_reference: "",
      },
    );
  }

  const visits = await listAll<VisitRef>(
    page,
    `/api/v1/projects/${projectId}/visits/?supplier=${supplierId}`,
  );
  let visit = visits.find(
    (item) =>
      item.visited_on === VISIT_DATE && item.internal_notes === VISIT_NOTES,
  );
  if (!visit) {
    visit = await apiRequest<VisitRef>(
      page,
      "POST",
      `/api/v1/projects/${projectId}/visits/`,
      {
        supplier: supplierId,
        visited_on: VISIT_DATE,
        internal_notes: VISIT_NOTES,
        requirements: [requirementId],
        options: [optionId],
      },
    );
  }
  const visitId = visit.id;

  const orders = await listAll<OrderRef>(
    page,
    `/api/v1/projects/${projectId}/purchase-orders/`,
  );
  let order = orders[0];
  if (!order) {
    const decisions = await listAll<DecisionRef>(
      page,
      `/api/v1/projects/${projectId}/requirements/${requirementId}/decisions/`,
    );
    let decision =
      decisions.find(
        (item) => item.option === optionId && item.state === "approved",
      ) ??
      decisions.find(
        (item) => item.option === optionId && item.state === "proposed",
      );
    if (!decision) {
      decision = await apiRequest<DecisionRef>(
        page,
        "POST",
        `/api/v1/projects/${projectId}/requirements/${requirementId}/decisions/`,
        { option: optionId, quantity: "1", note: "" },
      );
    }
    if (decision.state !== "approved") {
      await apiRequest<DecisionRef>(
        page,
        "POST",
        `/api/v1/projects/${projectId}/decisions/${decision.id}/approve/`,
      );
    }
    order = await apiRequest<OrderRef>(
      page,
      "POST",
      `/api/v1/projects/${projectId}/purchase-orders/`,
      {
        supplier: supplierId,
        lines: [
          {
            decision: decision.id,
            quantity: "1",
            unit_price: ORDER_PRICE,
            tax_basis: "inclusive",
          },
        ],
      },
      { "Idempotency-Key": `visual-baseline-${projectId}-order` },
    );
  }

  const revisions = await listAll<RevisionRef>(
    page,
    `/api/v1/projects/${projectId}/schedule-revisions/`,
  );
  let revision = revisions.find((item) => item.title === REVISION_TITLE);
  if (!revision) {
    revision = await apiRequest<RevisionRef>(
      page,
      "POST",
      `/api/v1/projects/${projectId}/schedule-revisions/`,
      {
        title: REVISION_TITLE,
        notes: "Fictional baseline schedule revision",
        include_prices: false,
        shared_with_external: false,
      },
      { "Idempotency-Key": `visual-baseline-${projectId}-revision` },
    );
  }

  // create_invitation revokes any prior pending invitation for the same
  // project+email, so exactly one pending invitation exists and the members
  // screenshot stays deterministic (its expiry timestamp is masked).
  const invitation = await apiRequest<InvitationRef>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/invitations/`,
    { email: INVITE_EMAIL, role: "builder" },
  );

  return {
    projectId,
    roomId,
    requirementId,
    supplierId,
    optionId,
    visitId,
    orderId: order.id,
    orderReference: order.reference,
    revisionId: revision.id,
    revisionNumber: revision.number,
    invitationToken: invitation.invitation_token,
  };
}

function buildRoutes(fixtures: Fixtures): {
  publicRoutes: RouteCase[];
  ownerRoutes: RouteCase[];
} {
  const pid = fixtures.projectId;
  const publicRoutes: RouteCase[] = [
    {
      shape: "/",
      slug: "home",
      name: "home",
      path: "/",
      ready: async (page) => {
        // U2: `/` is a client-side auth-aware redirect (signed out → /login).
        await expect(page).toHaveURL(/\/login\/?$/);
        await expect(
          page.getByRole("heading", { name: "Sign in" }),
        ).toBeVisible();
      },
    },
    {
      shape: "/login/",
      slug: "login",
      name: "login",
      path: "/login/",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Sign in" }),
        ).toBeVisible();
      },
    },
    {
      shape: "/mfa/",
      slug: "mfa",
      name: "mfa",
      path: "/mfa/",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Two-factor verification" }),
        ).toBeVisible();
      },
    },
    {
      shape: "/reset-password/",
      slug: "reset-password",
      name: "reset password",
      path: "/reset-password/",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Reset your password" }),
        ).toBeVisible();
      },
    },
    {
      shape: "/reset-password/confirm/",
      slug: "reset-password-confirm",
      name: "reset password confirm",
      path: "/reset-password/confirm/?token=fictional-reset-token",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Choose a new password" }),
        ).toBeVisible();
      },
    },
    {
      shape: "/invite/{token}/",
      slug: "invite",
      name: "invite",
      path: `/invite/${fixtures.invitationToken}/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Accept invitation" }),
        ).toBeVisible();
        await expect(
          page.getByRole("button", {
            name: "Accept invitation and create account",
          }),
        ).toBeVisible();
        await expect(page.getByText(PROJECT_NAME)).toBeVisible();
      },
    },
  ];

  const ownerRoutes: RouteCase[] = [
    {
      shape: "/account/",
      slug: "account",
      name: "account",
      path: "/account/",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Account" }),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/",
      slug: "projects",
      name: "projects list",
      path: "/projects/",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Your projects" }),
        ).toBeVisible();
        await expect(
          page.getByRole("link", { name: PROJECT_NAME }),
        ).toBeVisible();
      },
    },
    {
      shape: "/change-password/",
      slug: "change-password",
      name: "change password",
      path: "/change-password/",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Change your password" }),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/",
      slug: "project-overview",
      name: "project overview",
      path: `/projects/${pid}/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: PROJECT_NAME, exact: true }),
        ).toBeVisible();
        await expect(
          page.getByRole("heading", { name: "Requirements by status" }),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/audit/",
      slug: "project-audit",
      name: "project audit",
      path: `/projects/${pid}/audit/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Audit log" }),
        ).toBeVisible();
        await expect(page.getByText(/Target:/).first()).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/budget/",
      slug: "project-budget",
      name: "project budget",
      path: `/projects/${pid}/budget/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Budget", exact: true }),
        ).toBeVisible();
        await expect(page.getByText("By category")).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/capture/",
      slug: "project-capture",
      name: "project capture",
      path: `/projects/${pid}/capture/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Capture an alternative" }),
        ).toBeVisible();
        await expect(page.locator("#capture-requirement")).toContainText(
          REQUIREMENT_NAME,
        );
        await expect(page.locator("#capture-supplier")).toContainText(
          SUPPLIER_NAME,
        );
      },
    },
    {
      shape: "/projects/{id}/files/",
      slug: "project-files",
      name: "project files",
      path: `/projects/${pid}/files/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Files", exact: true }),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/members/",
      slug: "project-members",
      name: "project members",
      path: `/projects/${pid}/members/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Members", exact: true }),
        ).toBeVisible();
        await expect(page.getByText(EMAIL).first()).toBeVisible();
        await expect(page.getByText(INVITE_EMAIL).first()).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/options/{optId}/",
      slug: "option-detail",
      name: "option detail",
      path: `/projects/${pid}/options/${fixtures.optionId}/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: OPTION_NAME, exact: true }),
        ).toBeVisible();
        await expect(
          page.getByRole("heading", { name: "Offers", exact: true }),
        ).toBeVisible();
        await expect(page.getByText(SUPPLIER_NAME).first()).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/orders/",
      slug: "orders",
      name: "orders list",
      path: `/projects/${pid}/orders/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Purchase orders" }),
        ).toBeVisible();
        await expect(
          page.getByRole("link", {
            name: fixtures.orderReference,
            exact: true,
          }),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/orders/{oid}/",
      slug: "order-detail",
      name: "order detail",
      path: `/projects/${pid}/orders/${fixtures.orderId}/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", {
            name: fixtures.orderReference,
            exact: true,
          }),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/requirements/",
      slug: "requirements",
      name: "requirements list",
      path: `/projects/${pid}/requirements/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Renovation items", exact: true }),
        ).toBeVisible();
        await expect(
          page.getByRole("link", { name: REQUIREMENT_NAME }),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/requirements/{reqId}/",
      slug: "requirement-detail",
      name: "requirement detail",
      path: `/projects/${pid}/requirements/${fixtures.requirementId}/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", {
            name: REQUIREMENT_NAME,
            exact: true,
          }),
        ).toBeVisible();
        await expect(
          page.getByRole("heading", { name: "Alternatives" }),
        ).toBeVisible();
        await expect(
          page.getByRole("link", { name: OPTION_NAME }).first(),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/requirements/{reqId}/compare/",
      slug: "requirement-compare",
      name: "requirement comparison",
      path: `/projects/${pid}/requirements/${fixtures.requirementId}/compare/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: /Compare alternatives/ }),
        ).toBeVisible();
        await expect(page.getByText(SUPPLIER_NAME).first()).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/rooms/",
      slug: "rooms",
      name: "rooms list",
      path: `/projects/${pid}/rooms/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: ROOM_NAME, exact: true }),
        ).toBeVisible();
        await expect(page.getByRole("link", { name: ROOM_NAME })).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/rooms/{roomId}/",
      slug: "room-detail",
      name: "room detail",
      path: `/projects/${pid}/rooms/${fixtures.roomId}/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: ROOM_NAME, exact: true }),
        ).toBeVisible();
        await expect(
          page.getByRole("link", { name: REQUIREMENT_NAME }),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/schedules/",
      slug: "schedules",
      name: "schedules list",
      path: `/projects/${pid}/schedules/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Schedule revisions" }),
        ).toBeVisible();
        await expect(
          page.getByRole("link", {
            name: `Revision ${fixtures.revisionNumber}: ${REVISION_TITLE}`,
          }),
        ).toBeVisible();
        await expect(
          page.getByRole("link", { name: "Download CSV" }).first(),
        ).toBeVisible({ timeout: 30_000 });
      },
    },
    {
      shape: "/projects/{id}/schedules/{revId}/",
      slug: "schedule-detail",
      name: "schedule detail",
      path: `/projects/${pid}/schedules/${fixtures.revisionId}/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", {
            name: `Revision ${fixtures.revisionNumber}: ${REVISION_TITLE}`,
          }),
        ).toBeVisible();
        await expect(
          page.getByRole("link", { name: "Download CSV" }),
        ).toBeVisible({ timeout: 30_000 });
      },
    },
    {
      shape: "/projects/{id}/settings/",
      slug: "project-settings",
      name: "project settings",
      path: `/projects/${pid}/settings/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Project settings" }),
        ).toBeVisible();
        await expect(
          page.getByRole("heading", { name: "Categories" }),
        ).toBeVisible();
        await expect(page.getByText("Flooring")).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/suppliers/",
      slug: "suppliers",
      name: "suppliers list",
      path: `/projects/${pid}/suppliers/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Suppliers", exact: true }),
        ).toBeVisible();
        await expect(page.getByText(SUPPLIER_NAME).first()).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/suppliers/{sid}/",
      slug: "supplier-detail",
      name: "supplier detail",
      path: `/projects/${pid}/suppliers/${fixtures.supplierId}/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: SUPPLIER_NAME, exact: true }),
        ).toBeVisible();
        await expect(
          page.getByRole("heading", { name: "Branches" }),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/visits/",
      slug: "visits",
      name: "visits list",
      path: `/projects/${pid}/visits/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Store visits" }),
        ).toBeVisible();
        await expect(
          page.getByRole("link", { name: new RegExp(SUPPLIER_NAME) }).first(),
        ).toBeVisible();
      },
    },
    {
      shape: "/projects/{id}/visits/{vid}/",
      slug: "visit-detail",
      name: "visit detail",
      path: `/projects/${pid}/visits/${fixtures.visitId}/`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: SUPPLIER_NAME }),
        ).toBeVisible();
        await expect(page.getByText(VISIT_NOTES)).toBeVisible();
      },
    },
  ];

  return { publicRoutes, ownerRoutes };
}

/**
 * Tag elements holding per-run dynamic values so screenshots are reviewable
 * and stable without touching application source or markup.
 */
async function dynamicMask(page: Page): Promise<Locator[]> {
  await page.evaluate((attribute) => {
    document
      .querySelectorAll(`[${attribute}]`)
      .forEach((element) => element.removeAttribute(attribute));
    const patterns: RegExp[] = [
      /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/, // ISO datetimes (history, activity, comments)
      /\d{1,2}[./-]\d{1,2}[./-]\d{4},?\s+\d{1,2}:\d{2}/, // toLocaleString timestamps
      /(?:Issued|Captured date:)\s*\d{4}-\d{2}-\d{2}/, // generated dates on schedules/capture
      /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i, // UUIDs
      /\b\d{13}\b/, // Date.now() suffixes from other e2e journeys
    ];
    const shouldMask = (value: string) =>
      patterns.some((pattern) => pattern.test(value));
    const walker = document.createTreeWalker(
      document.body,
      NodeFilter.SHOW_TEXT,
    );
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (!(node.textContent ?? "").trim()) continue;
      const parent = node.parentElement;
      if (!parent) continue;
      // React splits JSX `Label: {value}` into separate text nodes, so match
      // against the containing element's text rather than the node fragment.
      if (!shouldMask(parent.textContent ?? "")) continue;
      if (!parent.closest(`[${attribute}]`)) {
        parent.setAttribute(attribute, "true");
      }
    }
    document
      .querySelectorAll('input[type="date"], input[type="datetime-local"]')
      .forEach((element) => element.setAttribute(attribute, "true"));
  }, MASK_ATTRIBUTE);
  const mask = page.locator(`[${MASK_ATTRIBUTE}="true"]`);
  return (await mask.count()) > 0 ? [mask] : [];
}

async function waitForSettledPage(page: Page) {
  await page.evaluate(async () => {
    if (document.fonts?.ready) await document.fonts.ready;
    await new Promise<void>((resolve) => {
      requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
    });
  });
}

test("U0 visual baseline: all 30 route shapes at 390x844 and 1440x900", async ({
  browser,
}) => {
  test.setTimeout(600_000);

  const contextOptions = {
    locale: "en-GB",
    timezoneId: "UTC",
    colorScheme: "light" as const,
    reducedMotion: "reduce" as const,
    deviceScaleFactor: 1,
  };

  const ownerContext = await browser.newContext({
    ...contextOptions,
    viewport: { width: 1440, height: 900 },
  });
  const ownerPage = await ownerContext.newPage();
  await signIn(ownerPage);
  const fixtures = await ensureFixtures(ownerPage);
  const { publicRoutes, ownerRoutes } = buildRoutes(fixtures);

  // Guard against route-table drift: every recorded shape must be captured
  // exactly once and no new route shape may escape the baseline.
  const expectedShapes = routeTable.routes.map((route) => route.pattern).sort();
  const capturedShapes = [...publicRoutes, ...ownerRoutes]
    .map((route) => route.shape)
    .sort();
  expect(capturedShapes).toEqual(expectedShapes);
  expect(capturedShapes).toHaveLength(30);

  const artifactRoot = path.join(
    process.cwd(),
    "test-results",
    "visual-baseline",
  );
  const referenceRoot = path.resolve(
    process.cwd(),
    "..",
    "docs",
    "ux",
    "baseline",
  );
  const updateReference = process.env.VISUAL_BASELINE_UPDATE_REFERENCE === "1";
  const manifest: Array<{
    slug: string;
    shape: string;
    viewport: string;
    artifact: string;
    reference?: string;
  }> = [];

  async function capture(
    page: Page,
    route: RouteCase,
    viewport: (typeof VIEWPORTS)[number],
  ) {
    await page.setViewportSize({
      width: viewport.width,
      height: viewport.height,
    });
    await page.goto(route.path);
    await route.ready(page);
    await waitForSettledPage(page);
    const mask = await dynamicMask(page);
    const artifactPath = path.join(
      artifactRoot,
      viewport.name,
      `${route.slug}.png`,
    );
    fs.mkdirSync(path.dirname(artifactPath), { recursive: true });
    await page.screenshot({
      path: artifactPath,
      fullPage: true,
      animations: "disabled",
      caret: "hide",
      mask,
      maskColor: MASK_COLOR,
    });
    let referencePath: string | undefined;
    if (updateReference && REFERENCE_ROUTE_SLUGS.has(route.slug)) {
      referencePath = path.join(
        referenceRoot,
        viewport.name,
        `${route.slug}.png`,
      );
      fs.mkdirSync(path.dirname(referencePath), { recursive: true });
      fs.copyFileSync(artifactPath, referencePath);
    }
    manifest.push({
      slug: route.slug,
      shape: route.shape,
      viewport: viewport.name,
      artifact: path.relative(process.cwd(), artifactPath),
      ...(referencePath
        ? {
            reference: path.relative(
              path.resolve(process.cwd(), ".."),
              referencePath,
            ),
          }
        : {}),
    });
  }

  const publicContext = await browser.newContext({
    ...contextOptions,
    viewport: { width: 1440, height: 900 },
  });
  try {
    const publicPage = await publicContext.newPage();
    for (const viewport of VIEWPORTS) {
      for (const route of publicRoutes) {
        await test.step(`public ${route.name} @ ${viewport.name}`, async () => {
          await capture(publicPage, route, viewport);
        });
      }
    }
  } finally {
    await publicContext.close();
  }

  try {
    for (const viewport of VIEWPORTS) {
      for (const route of ownerRoutes) {
        await test.step(`owner ${route.name} @ ${viewport.name}`, async () => {
          await capture(ownerPage, route, viewport);
        });
      }
    }
  } finally {
    await ownerContext.close();
  }

  fs.mkdirSync(artifactRoot, { recursive: true });
  fs.writeFileSync(
    path.join(artifactRoot, "manifest.json"),
    JSON.stringify(
      {
        plan: "docs/plans/renovation-manager-ux-implementation-plan.md U0-T1",
        generated_at: new Date().toISOString(),
        viewports: VIEWPORTS.map((viewport) => viewport.name),
        routes: [...publicRoutes, ...ownerRoutes].map((route) => ({
          shape: route.shape,
          slug: route.slug,
        })),
        screenshots: manifest,
      },
      null,
      2,
    ),
  );
  expect(manifest).toHaveLength(VIEWPORTS.length * 30);
});
