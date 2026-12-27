import AxeBuilder from "@axe-core/playwright";
import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

// Phase 15 route sweep: every page under frontend/src/app is visited at desktop
// and 360px with axe, horizontal-overflow and basic keyboard checks.
// Filename sorts before auth.spec.ts, which enables MFA on the seeded user.
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";

type RouteCase = {
  name: string;
  path: string;
  ready: (page: Page) => Promise<void>;
};

interface Fixtures {
  projectId: string;
  projectName: string;
  roomId: string;
  roomName: string;
  supplierId: string;
  supplierName: string;
  requirementId: string;
  requirementName: string;
  optionId: string;
  optionName: string;
  visitId: string;
  orderId: string;
  orderReference: string;
  revisionId: string;
  revisionNumber: number;
  revisionTitle: string;
  invitationToken: string;
}

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects/);
}

function formatViolations(
  violations: Awaited<ReturnType<AxeBuilder["analyze"]>>["violations"],
): string {
  return violations
    .map(
      (violation) =>
        `${violation.id} (${violation.impact ?? "unknown"}): ${violation.nodes
          .map((node) => node.target.join(" "))
          .join(", ")}`,
    )
    .join("\n");
}

async function expectNoAxeViolations(
  page: Page,
  label: string,
  include?: string,
) {
  let builder = new AxeBuilder({ page });
  if (include) builder = builder.include(include);
  const results = await builder.analyze();
  expect(
    results.violations,
    `${label} axe violations:\n${formatViolations(results.violations)}`,
  ).toEqual([]);
}

async function waitForLayout(page: Page) {
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
      }),
  );
}

async function expectNoHorizontalOverflow(page: Page, label: string) {
  await waitForLayout(page);
  const metrics = await page.evaluate(() => {
    const root = document.documentElement;
    const body = document.body;
    return {
      scrollWidth: Math.max(root.scrollWidth, body ? body.scrollWidth : 0),
      clientWidth: root.clientWidth,
    };
  });
  expect(
    metrics.scrollWidth,
    `${label} horizontal overflow: scrollWidth ${metrics.scrollWidth} > clientWidth ${metrics.clientWidth}`,
  ).toBeLessThanOrEqual(metrics.clientWidth + 1);
}

async function expectKeyboardEntry(page: Page, label: string) {
  await page.evaluate(() => {
    if (document.activeElement instanceof HTMLElement)
      document.activeElement.blur();
    window.scrollTo(0, 0);
  });
  await page.keyboard.press("Tab");
  const focused = await page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    if (!el) return null;
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    return {
      text: (el.textContent ?? "").trim(),
      tag: el.tagName,
      href: el.getAttribute("href"),
      outlineStyle: style.outlineStyle,
      boxShadow: style.boxShadow,
      width: rect.width,
      height: rect.height,
    };
  });
  expect(focused, `${label} has no focused element after Tab`).not.toBeNull();
  expect(
    focused?.text,
    `${label} first Tab should reach the skip link`,
  ).toContain("Skip to main content");
  expect(focused?.href).toBe("#main-content");
  expect(focused?.width ?? 0).toBeGreaterThan(0);
  expect(focused?.height ?? 0).toBeGreaterThan(0);
  const hasVisibleFocus =
    focused?.outlineStyle !== "none" ||
    (focused?.boxShadow ?? "none") !== "none";
  expect(
    hasVisibleFocus,
    `${label} skip link has no visible focus indicator`,
  ).toBe(true);
  await page.keyboard.press("Enter");
  await expect
    .poll(() => page.evaluate(() => window.location.hash))
    .toBe("#main-content");
}

async function checkRouteAtViewports(
  page: Page,
  route: RouteCase,
  includeKeyboard = true,
) {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(route.path);
  await route.ready(page);

  await test.step(`${route.name} — desktop axe/overflow`, async () => {
    await expectNoHorizontalOverflow(page, `${route.name} (1280px)`);
    await expectNoAxeViolations(page, `${route.name} (1280px)`);
    if (includeKeyboard) {
      await expectKeyboardEntry(page, `${route.name} (1280px)`);
    }
  });

  await test.step(`${route.name} — 360px axe/overflow`, async () => {
    await page.setViewportSize({ width: 360, height: 740 });
    await expectNoHorizontalOverflow(page, `${route.name} (360px)`);
    await expectNoAxeViolations(page, `${route.name} (360px)`);
  });

  await page.setViewportSize({ width: 1280, height: 900 });
}

const PUBLIC_ROUTES: RouteCase[] = [
  {
    name: "home",
    path: "/",
    ready: async (page) => {
      // `/` is a client-side auth-aware redirect: signed out → /login.
      await expect(page).toHaveURL(/\/login\/?$/);
      await expect(
        page.getByRole("heading", { name: "Sign in" }),
      ).toBeVisible();
    },
  },
  {
    name: "login",
    path: "/login",
    ready: async (page) => {
      await expect(
        page.getByRole("heading", { name: "Sign in" }),
      ).toBeVisible();
    },
  },
  {
    name: "mfa",
    path: "/mfa",
    ready: async (page) => {
      await expect(
        page.getByRole("heading", { name: "Two-factor verification" }),
      ).toBeVisible();
    },
  },
  {
    name: "reset password request",
    path: "/reset-password",
    ready: async (page) => {
      await expect(
        page.getByRole("heading", { name: "Reset your password" }),
      ).toBeVisible();
    },
  },
  {
    name: "reset password confirm",
    path: "/reset-password/confirm?token=fictional-reset-token",
    ready: async (page) => {
      await expect(
        page.getByRole("heading", { name: "Choose a new password" }),
      ).toBeVisible();
    },
  },
  {
    // Error/expired state of the public invitation page (valid token covered below).
    name: "invite invalid token",
    path: "/invite/not-a-real-invitation-token",
    ready: async (page) => {
      // Filter by message: Next.js also mounts an empty route-announcer alert
      // (id="__next-route-announcer__"), so an unfiltered role selector is
      // ambiguous in strict mode.
      await expect(
        page
          .getByRole("alert")
          .filter({ hasText: "Invitation link is invalid or expired." }),
      ).toBeVisible();
    },
  },
];

async function apiRequest<T>(
  page: Page,
  method: "GET" | "POST" | "PATCH" | "DELETE",
  path: string,
  body?: unknown,
  headers: Record<string, string> = {},
): Promise<T> {
  return page.evaluate(
    async ({ method, path, body, headers }) => {
      const cookie = document.cookie
        .split(";")
        .map((part) => part.trim())
        .find((part) => part.startsWith("csrftoken="));
      const csrf = cookie
        ? decodeURIComponent(cookie.split("=").slice(1).join("="))
        : "";
      const requestHeaders: Record<string, string> = { ...headers };
      if (csrf) requestHeaders["X-CSRFToken"] = csrf;
      if (body !== undefined)
        requestHeaders["Content-Type"] = "application/json";
      const init: RequestInit = {
        method,
        credentials: "include",
        headers: requestHeaders,
      };
      if (body !== undefined) init.body = JSON.stringify(body);
      const response = await fetch(path, init);
      const text = await response.text();
      let parsed: unknown = null;
      try {
        parsed = text ? JSON.parse(text) : null;
      } catch {
        parsed = text;
      }
      if (!response.ok) {
        throw new Error(
          `${method} ${path} failed (${response.status}): ${text}`,
        );
      }
      return parsed;
    },
    { method, path, body, headers },
  ) as Promise<T>;
}

async function createFixtures(page: Page): Promise<Fixtures> {
  const stamp = Date.now();
  const projectName = `E2E Sweep Project ${stamp}`;
  const roomName = `E2E Sweep Room ${stamp}`;
  const supplierName = `E2E Sweep Supplier ${stamp}`;
  const requirementName = `E2E Sweep Requirement ${stamp}`;
  const optionName = `E2E Sweep Option ${stamp}`;
  const revisionTitle = `E2E Sweep Revision ${stamp}`;

  const project = await apiRequest<{ id: string }>(
    page,
    "POST",
    "/api/v1/projects/",
    {
      name: projectName,
    },
  );
  const projectId = project.id;

  const categories = await apiRequest<{ results: Array<{ id: string }> }>(
    page,
    "GET",
    `/api/v1/projects/${projectId}/categories/`,
  );
  const categoryId = categories.results[0]?.id;
  expect(categoryId).toBeTruthy();

  const room = await apiRequest<{ id: string }>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/rooms/`,
    {
      name: roomName,
      room_type: "kitchen",
    },
  );
  const supplier = await apiRequest<{ id: string }>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/suppliers/`,
    {
      name: supplierName,
      supplier_type: "retailer",
    },
  );
  const requirement = await apiRequest<{ id: string }>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/requirements/`,
    {
      name: requirementName,
      category: categoryId,
      room: room.id,
      quantity: "1",
      unit: "each",
      priority: "normal",
    },
  );
  const option = await apiRequest<{ id: string }>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/options/`,
    {
      requirement: requirement.id,
      name: optionName,
    },
  );
  const visit = await apiRequest<{ id: string }>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/visits/`,
    {
      supplier: supplier.id,
      visited_on: "2026-01-15",
      internal_notes: "Fictional sweep visit note",
      requirements: [requirement.id],
      options: [option.id],
    },
  );

  const decision = await apiRequest<{ id: string }>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/requirements/${requirement.id}/decisions/`,
    { option: option.id, quantity: "1", note: "" },
  );
  await apiRequest(
    page,
    "POST",
    `/api/v1/projects/${projectId}/decisions/${decision.id}/approve/`,
  );

  const order = await apiRequest<{ id: string; reference: string }>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/purchase-orders/`,
    {
      supplier: supplier.id,
      lines: [
        {
          decision: decision.id,
          quantity: "1",
          unit_price: "10.0000",
          tax_basis: "inclusive",
        },
      ],
    },
    { "Idempotency-Key": `sweep-order-${stamp}` },
  );

  const revision = await apiRequest<{ id: string; number: number }>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/schedule-revisions/`,
    {
      title: revisionTitle,
      notes: "Fictional sweep schedule",
      include_prices: false,
      shared_with_external: false,
    },
    { "Idempotency-Key": `sweep-revision-${stamp}` },
  );

  const invitation = await apiRequest<{ invitation_token: string }>(
    page,
    "POST",
    `/api/v1/projects/${projectId}/invitations/`,
    { email: `sweep-invite-${stamp}@example.com`, role: "builder" },
  );
  expect(invitation.invitation_token).toBeTruthy();

  return {
    projectId,
    projectName,
    roomId: room.id,
    roomName,
    supplierId: supplier.id,
    supplierName,
    requirementId: requirement.id,
    requirementName,
    optionId: option.id,
    optionName,
    visitId: visit.id,
    orderId: order.id,
    orderReference: order.reference,
    revisionId: revision.id,
    revisionNumber: revision.number,
    revisionTitle,
    invitationToken: invitation.invitation_token,
  };
}

function projectRoutes(fixtures: Fixtures): RouteCase[] {
  const pid = fixtures.projectId;
  return [
    {
      name: "account",
      path: "/account",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Account" }),
        ).toBeVisible();
      },
    },
    {
      name: "change password",
      path: "/change-password",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Change your password" }),
        ).toBeVisible();
      },
    },
    {
      name: "projects list",
      path: "/projects",
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Your projects" }),
        ).toBeVisible();
      },
    },
    {
      name: "project overview",
      path: `/projects/${pid}`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", {
            name: fixtures.projectName,
            exact: true,
          }),
        ).toBeVisible();
      },
    },
    {
      name: "project audit",
      path: `/projects/${pid}/audit`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Audit log" }),
        ).toBeVisible();
      },
    },
    {
      name: "project budget",
      path: `/projects/${pid}/budget`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Budget", exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "project capture",
      path: `/projects/${pid}/capture`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Add", exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "project files",
      path: `/projects/${pid}/files`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Photos", exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "project members",
      path: `/projects/${pid}/members`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Members", exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "option detail",
      path: `/projects/${pid}/options/${fixtures.optionId}`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: fixtures.optionName, exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "orders list",
      path: `/projects/${pid}/orders`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Orders", exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "order detail",
      path: `/projects/${pid}/orders/${fixtures.orderId}`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", {
            name: `${fixtures.supplierName}, ${fixtures.orderReference}`,
          }),
        ).toBeVisible();
      },
    },
    {
      name: "requirements list",
      path: `/projects/${pid}/requirements`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "All items", exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "requirement detail",
      path: `/projects/${pid}/requirements/${fixtures.requirementId}`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", {
            name: fixtures.requirementName,
            exact: true,
          }),
        ).toBeVisible();
      },
    },
    {
      name: "requirement comparison",
      path: `/projects/${pid}/requirements/${fixtures.requirementId}/compare`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: /Compare alternatives/ }),
        ).toBeVisible();
      },
    },
    {
      name: "rooms list",
      path: `/projects/${pid}/rooms`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: fixtures.roomName, exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "room detail",
      path: `/projects/${pid}/rooms/${fixtures.roomId}`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: fixtures.roomName, exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "schedules list",
      path: `/projects/${pid}/schedules`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Schedules", exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "schedule detail",
      path: `/projects/${pid}/schedules/${fixtures.revisionId}`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", {
            name: `${fixtures.revisionNumber}. ${fixtures.revisionTitle}`,
          }),
        ).toBeVisible();
      },
    },
    {
      name: "project settings",
      path: `/projects/${pid}/settings`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Project settings" }),
        ).toBeVisible();
      },
    },
    {
      name: "suppliers list",
      path: `/projects/${pid}/suppliers`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Stores", exact: true }),
        ).toBeVisible();
      },
    },
    {
      name: "supplier detail",
      path: `/projects/${pid}/suppliers/${fixtures.supplierId}`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", {
            name: fixtures.supplierName,
            exact: true,
          }),
        ).toBeVisible();
      },
    },
    {
      name: "visits list",
      path: `/projects/${pid}/visits`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: "Store visits" }),
        ).toBeVisible();
      },
    },
    {
      name: "visit detail",
      path: `/projects/${pid}/visits/${fixtures.visitId}`,
      ready: async (page) => {
        await expect(
          page.getByRole("heading", { name: fixtures.supplierName }),
        ).toBeVisible();
      },
    },
  ];
}

async function checkHealthz(request: APIRequestContext) {
  const response = await request.get("/healthz");
  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual({ status: "ok" });
}

test("phase 15 axe sweep: public routes desktop + 360px, healthz", async ({
  page,
  request,
}) => {
  test.setTimeout(180_000);
  for (const route of PUBLIC_ROUTES) {
    await test.step(route.name, async () => {
      await checkRouteAtViewports(page, route);
    });
  }
  await test.step("healthz JSON route", async () => {
    await checkHealthz(request);
  });
});

test("phase 15 axe sweep: all authenticated project routes desktop + 360px", async ({
  browser,
}) => {
  test.setTimeout(300_000);
  const context = await browser.newContext();
  const page = await context.newPage();
  await signIn(page);
  const fixtures = await createFixtures(page);
  const routes = projectRoutes(fixtures);

  for (const route of routes) {
    await test.step(route.name, async () => {
      await checkRouteAtViewports(page, route);
    });
  }

  await test.step("valid invitation page (signed out)", async () => {
    const inviteContext = await browser.newContext();
    try {
      const invitePage = await inviteContext.newPage();
      await checkRouteAtViewports(invitePage, {
        name: "invite valid token",
        path: `/invite/${fixtures.invitationToken}`,
        ready: async (p) => {
          await expect(
            p.getByRole("heading", { name: "Accept invitation" }),
          ).toBeVisible();
        },
      });
    } finally {
      await inviteContext.close();
    }
  });

  await test.step("shell overlays: menus at 1280px and drawer/sheet at 360px", async () => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(`/projects/${fixtures.projectId}/rooms`);
    await expect(
      page.getByRole("heading", { name: fixtures.roomName, exact: true }),
    ).toBeVisible();

    await page.getByRole("button", { name: "Account menu" }).click();
    await expect(page.getByRole("menu")).toBeVisible();
    await page.waitForTimeout(250);
    await expectNoAxeViolations(page, "account menu 1280px", '[role="menu"]');
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toBeHidden();

    await page
      .getByRole("banner")
      .getByRole("button", { name: "Add", exact: true })
      .click();
    const addSheet = page.getByRole("dialog", { name: "Add", exact: true });
    await expect(addSheet.getByRole("button", { name: "Room", exact: true })).toBeVisible();
    await page.waitForTimeout(250);
    await expectNoAxeViolations(page, "add sheet 1280px");
    await page.keyboard.press("Escape");
    await expect(addSheet).toBeHidden();

    await page.getByRole("button", { name: /project switcher/i }).click();
    await expect(page.getByRole("menu")).toBeVisible();
    await expect(
      page.getByRole("menu").getByText("All projects"),
    ).toBeVisible();
    await page.waitForTimeout(250);
    await expectNoAxeViolations(
      page,
      "project switcher 1280px",
      '[role="menu"]',
    );
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toBeHidden();

    await page.setViewportSize({ width: 360, height: 740 });
    await page.getByRole("button", { name: "Open menu" }).click();
    await expect(page.getByTestId("side-menu-drawer")).toBeVisible();
    await page.waitForTimeout(250);
    await expectNoAxeViolations(page, "drawer 360px");
    await expectNoHorizontalOverflow(page, "drawer 360px");
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("side-menu-drawer")).toBeHidden();

    const bottomNav = page.getByRole("navigation", {
      name: "Bottom navigation",
    });
    await bottomNav.getByRole("button", { name: "Add" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.waitForTimeout(250);
    await expectNoAxeViolations(page, "add sheet 360px");
    await expectNoHorizontalOverflow(page, "add sheet 360px");
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toBeHidden();
  });

  // Also exercise the signed-in accept-invitation view in the owner context.
  await test.step("valid invitation page (signed in)", async () => {
    await checkRouteAtViewports(page, {
      name: "invite valid token signed in",
      path: `/invite/${fixtures.invitationToken}`,
      ready: async (p) => {
        await expect(
          p.getByRole("heading", { name: "Accept invitation" }),
        ).toBeVisible();
        await expect(p.getByText(/You are signed in as/)).toBeVisible();
      },
    });
  });

  await context.close();
});
