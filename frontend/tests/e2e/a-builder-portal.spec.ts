import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

// Journey 6 (plan §13): issue a revision, invite a builder, builder accepts
// and sees only shared content, owner revokes, builder is denied.
// Filename sorts early (after 0-schedules) for throttle headroom and before
// auth.spec.ts enables MFA on the seeded user.
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
}

async function expectNoAxeViolations(page: Page) {
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
}

test("phase 12 journey 6: shared revision, builder portal, revoke denies; axe desktop+360px", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase12 ${stamp}`;
  const reqName = `E2E Portal Req ${stamp}`;
  const hiddenReqName = `E2E Portal Hidden ${stamp}`;
  const optionName = `E2E Portal Option ${stamp}`;
  const revisionTitle = `E2E Portal Revision ${stamp}`;
  const builderEmail = `portal-builder-${stamp}@example.com`;
  const builderPassword = "builder-password-12345";

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Approved requirement + option (shared content) and a candidate
  // requirement that must stay invisible to the builder.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("1");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await page.getByRole("link", { name: reqName }).click();
  await page.getByRole("button", { name: "Add alternative" }).click();
  await page.getByLabel("Alternative name").fill(optionName);
  await page.getByRole("button", { name: "Create alternative" }).click();
  await expect(page.getByRole("link", { name: optionName })).toBeVisible();
  await page.getByLabel("Option", { exact: true }).selectOption({ index: 1 });
  await page.getByRole("button", { name: "Propose decision" }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve decision" })
    .click();
  await expect(page.getByText(/approved/).first()).toBeVisible();

  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(hiddenReqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("1");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: hiddenReqName })).toBeVisible();

  // Issue a shared (no-prices) revision.
  await page.goto(`/projects/${projectId}/schedules`);
  await page.getByLabel("Title").fill(revisionTitle);
  await page.getByLabel("Share with builder/viewer").check();
  await page.getByRole("button", { name: "Issue revision" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Issue revision" })
    .click();
  await expect(
    page.getByText(new RegExp(`Revision 1: ${revisionTitle}`)),
  ).toBeVisible();
  await expect(page.getByText(/shared/).first()).toBeVisible();

  // Invite the builder (no price/budget/order flags).
  await clickMenuLink(page, "Members");
  await page.getByLabel("Email address").fill(builderEmail);
  await page.getByLabel("Role", { exact: true }).selectOption("builder");
  await page.getByRole("button", { name: "Send invitation" }).click();
  const linkBox = page.getByTestId("invitation-link");
  await expect(linkBox).toBeVisible();
  const linkText = (
    (await linkBox.locator("p").nth(1).textContent()) ?? ""
  ).trim();
  const invitePath = linkText.match(/\/invite\/[^\s]+/)?.[0] ?? "";
  expect(invitePath).toContain("/invite/");

  // Builder accepts in a second context and signs in.
  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await builderPage.goto(invitePath);
  await expect(
    builderPage.getByRole("heading", { name: "Accept invitation" }),
  ).toBeVisible();
  await builderPage.getByLabel("Display name").fill("E2E Portal Builder");
  await builderPage.getByLabel("Password").fill(builderPassword);
  await builderPage
    .getByRole("button", { name: "Accept invitation and create account" })
    .click();
  await expect(builderPage).toHaveURL(/\/login\/?\?next=/);
  await builderPage.getByLabel("Email").fill(builderEmail);
  await builderPage.getByLabel("Password").fill(builderPassword);
  await builderPage.getByRole("button", { name: "Sign in" }).click();
  await expect(builderPage).toHaveURL(
    new RegExp(`/projects/${projectId}/requirements/?$`),
  );

  // Builder portal nav (ADR 0025): Approved selections, no internal links.
  const nav = builderPage.getByRole("navigation", { name: "Project" });
  await expect(
    nav.getByRole("link", { name: "Approved selections" }),
  ).toBeVisible();
  await expect(nav.getByRole("link", { name: "Members" })).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "Stores" })).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "Store visits" })).toHaveCount(0);
  await expect(
    nav.getByRole("link", { name: "Settings", exact: true }),
  ).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "Audit log" })).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "Orders" })).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "Budget" })).toHaveCount(0);
  await expect(builderPage.getByText("Shared with you").first()).toBeVisible();
  await expectNoAxeViolations(builderPage);

  // Approved selections: approved requirement visible, candidate hidden.
  await nav.getByRole("link", { name: "Approved selections" }).click();
  await expect(
    builderPage.getByRole("heading", { name: "Approved selections" }),
  ).toBeVisible();
  await expect(
    builderPage.getByText(/Shared with you: only approved selections/),
  ).toBeVisible();
  await expect(builderPage.getByRole("link", { name: reqName })).toBeVisible();
  await expect(
    builderPage.getByRole("link", { name: hiddenReqName }),
  ).toHaveCount(0);
  await expectNoAxeViolations(builderPage);

  // Shared revision downloadable (CSV only); members page forbidden for externals.
  await builderPage.goto(`/projects/${projectId}/schedules`);
  await expect(
    builderPage.getByText(new RegExp(`Revision 1: ${revisionTitle}`)),
  ).toBeVisible();
  const csvHref = await builderPage
    .getByRole("link", { name: "Download CSV" })
    .first()
    .getAttribute("href");
  const csvResponse = await builderPage.request.get(csvHref ?? "");
  expect(csvResponse.status()).toBe(200);
  await builderPage.goto(`/projects/${projectId}/members`);
  await expect(
    builderPage.getByText(/Members are managed by the project owner/),
  ).toBeVisible();
  await expectNoAxeViolations(builderPage);

  // 360px: approved selections still usable and the drawer keeps no internal
  // links; keyboard Escape closes and returns focus to the menu trigger.
  await builderPage.setViewportSize({ width: 360, height: 740 });
  await builderPage.goto(`/projects/${projectId}/requirements`);
  await expect(
    builderPage.getByRole("heading", { name: "Approved selections" }),
  ).toBeVisible();
  await expectNoAxeViolations(builderPage);
  await builderPage.getByRole("button", { name: "Open menu" }).click();
  const drawer = builderPage.getByTestId("side-menu-drawer");
  await expect(drawer).toBeVisible();
  const drawerNav = drawer.getByRole("navigation", { name: "Project" });
  await expect(
    drawerNav.getByRole("link", { name: "Approved selections" }),
  ).toBeVisible();
  await expect(drawerNav.getByRole("link", { name: "Stores" })).toHaveCount(0);
  await expect(drawerNav.getByRole("link", { name: "Members" })).toHaveCount(0);
  await expect(
    builderPage
      .getByRole("banner")
      .getByRole("button", { name: "Add", exact: true }),
  ).toHaveCount(0);
  await builderPage.waitForTimeout(250);
  await expectNoAxeViolations(builderPage);
  await builderPage.keyboard.press("Escape");
  await expect(drawer).toBeHidden();
  await expect(
    builderPage.getByRole("button", { name: "Open menu" }),
  ).toBeFocused();

  // Owner revokes; builder's next navigation is the generic 404 (ADR 0025).
  await page.goto(`/projects/${projectId}/members`);
  const builderCard = page.locator("li", { hasText: builderEmail });
  await builderCard.getByRole("button", { name: "Revoke access" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Revoke access" }).click();
  await expect(dialog).toBeHidden();
  await builderPage.goto(`/projects/${projectId}`);
  await expect(builderPage.getByText(/404 — Not found/)).toBeVisible();

  await builderContext.close();
});
