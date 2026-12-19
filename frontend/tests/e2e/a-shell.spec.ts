import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { openAccountMenu, openProjectSwitcher } from "./navigation";

// U2 shell/navigation/breadcrumbs/default landing. Filename sorts before
// auth.spec.ts (which enables MFA on the seeded user).
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects\/?$/);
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
    results.violations.map(
      (violation) =>
        `${violation.id}: ${violation.nodes
          .map((node) => node.target.join(" "))
          .join(", ")}`,
    ),
    `${label} axe violations`,
  ).toEqual([]);
}

async function expectNoHorizontalOverflow(page: Page, label: string) {
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
      }),
  );
  const overflow = await page.evaluate(
    () =>
      document.documentElement.scrollWidth >
      document.documentElement.clientWidth,
  );
  expect(overflow, `${label} has horizontal overflow`).toBe(false);
}

async function expectSkipLinkFirstTab(page: Page, label: string) {
  await page.evaluate(() => {
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
    window.scrollTo(0, 0);
  });
  await page.keyboard.press("Tab");
  const focus = await page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    return {
      text: (el?.textContent ?? "").trim(),
      href: el?.getAttribute("href") ?? null,
    };
  });
  expect(focus.text, `${label} first Tab should reach the skip link`).toContain(
    "Skip to main content",
  );
  expect(focus.href).toBe("#main-content");
}

test("U2 shell: desktop sidebar, breadcrumbs, aria-current, menus, skip link and remembered collapse", async ({
  page,
}) => {
  await signIn(page);
  // Fresh document load so the first Tab starts from the top of the DOM.
  await page.goto("/projects");
  await expect(
    page.getByRole("heading", { name: "Your projects" }),
  ).toBeVisible();

  const side = page.getByRole("complementary", { name: "Side menu" });
  await expect(side).toBeVisible();
  await expect(
    side.getByRole("link", { name: "Projects", exact: true }),
  ).toHaveAttribute("aria-current", "page");
  await expect(
    side.getByRole("link", { name: "Account settings" }),
  ).toBeVisible();
  await expect(
    side.getByRole("button", { name: "Sign out", exact: true }),
  ).toBeVisible();
  await expectSkipLinkFirstTab(page, "/projects");
  await expectNoAxeViolations(page, "/projects desktop");

  // Create a project: desktop owner lands on Rooms.
  const projectName = `E2E Shell Project ${Date.now()}`;
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);
  await expect(
    page.getByRole("heading", { name: "Rooms", exact: true }),
  ).toBeVisible();
  await expect(
    side.getByRole("link", { name: "Rooms", exact: true }),
  ).toHaveAttribute("aria-current", "page");

  // No page repeats shell navigation options; breadcrumbs show the final crumb.
  await expect(page.getByText("Project tools")).toHaveCount(0);
  await expect(page.getByText("Project menu")).toHaveCount(0);
  const crumbs = page.getByRole("navigation", { name: "Breadcrumb" });
  await expect(crumbs).toBeVisible();
  await expect(crumbs.locator('[aria-current="page"]')).toHaveText("Rooms");
  await expectNoHorizontalOverflow(page, "/rooms desktop");
  await expectNoAxeViolations(page, "/rooms desktop");

  // Add menu is capability-filtered and axe-clean with the menu open. The
  // menu is modal (Radix aria-hides the rest of the app), so axe analyses the
  // active menu surface after its entrance animation settles.
  await page.getByRole("button", { name: "Add", exact: true }).click();
  const addMenu = page.getByRole("menu");
  await expect(addMenu).toBeVisible();
  for (const label of [
    "Store visit",
    "Product photo",
    "Renovation item",
    "Room",
    "Store",
  ]) {
    await expect(
      addMenu.getByRole("menuitem", { name: label, exact: true }),
    ).toBeVisible();
  }
  await page.waitForTimeout(250);
  await expectNoAxeViolations(page, "add menu open", '[role="menu"]');
  await page.keyboard.press("Escape");
  await expect(addMenu).toBeHidden();

  // Temporary U2 destination: Add → Store visit opens the existing route.
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await page
    .getByRole("menu")
    .getByRole("menuitem", { name: "Store visit", exact: true })
    .click();
  await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/visits/?$`));
  await expect(
    page.getByRole("heading", { name: "Store visits" }),
  ).toBeVisible();
  await page.goto(`/projects/${projectId}/rooms`);
  await expect(
    page.getByRole("heading", { name: "Rooms", exact: true }),
  ).toBeVisible();

  // Account and project switcher menus.
  await openAccountMenu(page);
  await expect(page.getByRole("menu")).toBeVisible();
  await expect(
    page.getByRole("menu").getByRole("menuitem", { name: "Account settings" }),
  ).toBeVisible();
  await expect(
    page.getByRole("menu").getByRole("menuitem", { name: "Sign out" }),
  ).toBeVisible();
  await page.waitForTimeout(250);
  await expectNoAxeViolations(page, "account menu open", '[role="menu"]');
  await page.keyboard.press("Escape");
  await expect(page.getByRole("menu")).toBeHidden();

  await openProjectSwitcher(page);
  await expect(
    page.getByRole("menu").getByText(projectName, { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("menu").getByRole("menuitem", { name: "All projects" }),
  ).toBeVisible();
  await expect(
    page.getByRole("menu").getByRole("menuitem", { name: "New project" }),
  ).toBeVisible();
  await page.waitForTimeout(250);
  await expectNoAxeViolations(page, "project switcher open", '[role="menu"]');
  await page.keyboard.press("Escape");
  await expect(page.getByRole("menu")).toBeHidden();

  // Sidebar collapse persists across reload.
  await side.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect(
    side.getByRole("button", { name: "Expand sidebar" }),
  ).toHaveAttribute("aria-expanded", "false");
  await page.reload();
  const collapsedSide = page.getByRole("complementary", {
    name: "Side menu",
  });
  await expect(
    collapsedSide.getByRole("button", { name: "Expand sidebar" }),
  ).toBeVisible();
  await collapsedSide.getByRole("button", { name: "Expand sidebar" }).click();
  await expect(
    collapsedSide.getByRole("button", { name: "Collapse sidebar" }),
  ).toBeVisible();
});

test("U2 shell: phone drawer keyboard/focus, bottom tabs, default landing, remembered tab and deep links", async ({
  browser,
}) => {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
  });
  const page = await context.newPage();
  try {
    await signIn(page);

    // Phone internal member creating a project lands on Stores (/visits).
    const projectName = `E2E Phone Shell ${Date.now()}`;
    await page.getByLabel("Project name").fill(projectName);
    await page.getByRole("button", { name: "Create project" }).click();
    await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/visits\/?$/);
    const projectId =
      page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
    expect(projectId).toHaveLength(36);
    await expect(
      page.getByRole("heading", { name: "Store visits" }),
    ).toBeVisible();

    const bottom = page.getByRole("navigation", {
      name: "Bottom navigation",
    });
    await expect(bottom).toBeVisible();
    await expect(
      bottom.getByRole("link", { name: "Stores", exact: true }),
    ).toHaveAttribute("aria-current", "page");
    await expect(
      bottom.getByRole("link", { name: "Items", exact: true }),
    ).toBeVisible();
    await expect(
      bottom.getByRole("button", { name: "Add", exact: true }),
    ).toBeVisible();
    await expect(
      bottom.getByRole("link", { name: "Rooms", exact: true }),
    ).toBeVisible();
    await expect(
      bottom.getByRole("link", { name: "Home", exact: true }),
    ).toBeVisible();

    // 360px: no horizontal overflow; skip link is first Tab target after reload.
    await page.setViewportSize({ width: 360, height: 740 });
    await page.reload();
    await expect(
      page.getByRole("heading", { name: "Store visits" }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page, "/visits 360");
    await expectSkipLinkFirstTab(page, "/visits 360");
    await expectNoAxeViolations(page, "/visits 360");

    // Keyboard drawer: Enter opens, focus trap and Escape + focus return.
    const openMenu = page.getByRole("button", { name: "Open menu" });
    await openMenu.focus();
    await page.keyboard.press("Enter");
    const drawer = page.getByTestId("side-menu-drawer");
    await expect(drawer).toBeVisible();
    await expect(
      page.getByRole("dialog", { name: "Navigation" }),
    ).toBeVisible();
    const drawerNav = drawer.getByRole("navigation", { name: "Project" });
    await expect(
      drawerNav.getByRole("link", { name: "Store visits" }),
    ).toHaveAttribute("aria-current", "page");
    await expect(
      drawerNav.getByRole("link", { name: "Account settings" }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page, "drawer 360");
    await page.waitForTimeout(250);
    await expectNoAxeViolations(page, "drawer 360");
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
    await expect(openMenu).toBeFocused();

    // Drawer link navigation closes the drawer, then Rooms writes the
    // remembered tab for this project/device.
    await openMenu.click();
    await expect(drawer).toBeVisible();
    await drawerNav.getByRole("link", { name: "Rooms", exact: true }).click();
    await expect(drawer).toBeHidden();
    await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/rooms/?$`));
    await expect(
      page.getByRole("heading", { name: "Rooms", exact: true }),
    ).toBeVisible();
    await expect(
      bottom.getByRole("link", { name: "Rooms", exact: true }),
    ).toHaveAttribute("aria-current", "page");

    // Default landing honors the remembered tab when re-entering the project.
    await page.goto("/projects");
    await expect(
      page.getByRole("heading", { name: "Your projects" }),
    ).toBeVisible();
    await page.getByRole("link", { name: projectName }).click();
    await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/rooms/?$`));

    // Deep links are never redirected/overridden by default landing.
    await page.goto(`/projects/${projectId}/settings`);
    await expect(page).toHaveURL(
      new RegExp(`/projects/${projectId}/settings/?$`),
    );
    await expect(
      page.getByRole("heading", { name: "Project settings" }),
    ).toBeVisible();
    await openMenu.click();
    await expect(drawer).toBeVisible();
    await expect(
      drawerNav.getByRole("link", { name: "Settings", exact: true }),
    ).toHaveAttribute("aria-current", "page");
    await drawer.getByRole("button", { name: "Close menu" }).click();
    await expect(drawer).toBeHidden();
    await expect(openMenu).toBeFocused();

    // Phone add sheet keyboard/Escape/focus return and axe.
    const addButton = bottom.getByRole("button", { name: "Add", exact: true });
    await addButton.focus();
    await page.keyboard.press("Enter");
    const sheet = page.getByRole("dialog", { name: "Add" });
    await expect(sheet).toBeVisible();
    await expect(
      sheet.getByRole("button", { name: "Room", exact: true }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page, "add sheet 360");
    await page.waitForTimeout(250);
    await expectNoAxeViolations(page, "add sheet 360");
    await page.keyboard.press("Escape");
    await expect(sheet).toBeHidden();
    await expect(addButton).toBeFocused();

    // Drawer sign out returns to login.
    await openMenu.click();
    await expect(drawer).toBeVisible();
    await drawer.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(page).toHaveURL(/\/login\/?$/);
  } finally {
    await context.close();
  }
});
