import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink, openAccountMenu } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

// NOTE: filename sorts before auth.spec.ts on purpose. Playwright runs files
// alphabetically with workers=1, and auth.spec.ts enables MFA on the seeded
// user; this journey must sign in before that happens.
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

test("phase 2 journey: create project, invite builder, accept in second context, revoke", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Project ${stamp}`;
  const builderEmail = `builder-${stamp}@example.com`;
  const builderPassword = "builder-password-12345";

  // Owner signs in and creates a project.
  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  await page.goto("/projects");
  await expect(
    page.getByRole("heading", { name: "Your projects" }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  // The shell names the project; the rooms page starts with its own title.
  await expect(
    page.getByRole("navigation", { name: "Breadcrumb" }).getByText(projectName),
  ).toBeVisible();
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Owner invites a builder from the Members page.
  await clickMenuLink(page, "Members");
  await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/members/?$`));
  await expectNoAxeViolations(page);

  await page.getByLabel("Email address").fill(builderEmail);
  await page.getByLabel("Role", { exact: true }).selectOption("builder");
  await page.getByRole("button", { name: "Send invitation" }).click();

  const linkBox = page.getByTestId("invitation-link");
  await expect(linkBox).toBeVisible();
  await expect(linkBox).toContainText("shown once");
  // The link is rendered in its own paragraph; textContent of the whole box
  // concatenates neighbouring elements without separators.
  const linkText = (
    (await linkBox.locator("p").nth(1).textContent()) ?? ""
  ).trim();
  const invitePath = linkText.match(/\/invite\/[^\s]+/)?.[0] ?? "";
  expect(invitePath).toContain("/invite/");

  // Second browser context: builder accepts as a new account.
  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await builderPage.goto(invitePath);
  await expect(
    builderPage.getByRole("heading", { name: "Accept invitation" }),
  ).toBeVisible();
  await expect(builderPage.getByText(projectName)).toBeVisible();
  await expectNoAxeViolations(builderPage);

  await builderPage.getByLabel("Display name").fill("E2E Builder");
  await builderPage.getByLabel("Password").fill(builderPassword);
  await builderPage
    .getByRole("button", { name: "Accept invitation and create account" })
    .click();
  // Backend accept creates the account but starts no session; the form sends
  // the new user to sign in with next back to the project.
  await expect(builderPage).toHaveURL(/\/login\/?\?next=/);
  await builderPage.getByLabel("Email").fill(builderEmail);
  await builderPage.getByLabel("Password").fill(builderPassword);
  await builderPage.getByRole("button", { name: "Sign in" }).click();
  await expect(builderPage).toHaveURL(
    new RegExp(`/projects/${projectId}/requirements/?$`),
  );
  // External role badge lives in the account menu (not duplicated chrome).
  await openAccountMenu(builderPage);
  await expect(
    builderPage.getByRole("menu").getByText("builder", { exact: true }),
  ).toBeVisible();
  await builderPage.keyboard.press("Escape");
  await expect(builderPage.getByRole("menu")).toBeHidden();
  // Builder-reduced navigation: no Settings or Audit log links.
  await expect(
    builderPage.getByRole("link", { name: "Settings", exact: true }),
  ).toHaveCount(0);
  await expect(
    builderPage.getByRole("link", { name: "Audit log" }),
  ).toHaveCount(0);
  // ADR 0025: external members get no Members link.
  await expect(
    builderPage
      .getByRole("navigation", { name: "Project" })
      .getByRole("link", { name: "Members" }),
  ).toHaveCount(0);

  // Owner revokes the builder.
  await page.goto(`/projects/${projectId}/members`);
  const builderCard = page.locator("li", { hasText: builderEmail });
  await builderCard.getByRole("button", { name: "Revoke access" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText(builderEmail);
  const revokeResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/members/") &&
      response.url().includes("/revoke/"),
  );
  await dialog.getByRole("button", { name: "Revoke access" }).click();
  const revokeResult = await revokeResponse;
  expect(revokeResult.status()).toBe(200);
  await expect(dialog).toBeHidden();
  await page.reload();
  await expect(builderCard).toHaveCount(0);

  // Builder's next navigation to the project is denied (404 state).
  await builderPage.goto(`/projects/${projectId}`);
  await expect(builderPage.getByText(/404 — Not found/)).toBeVisible();

  await builderContext.close();
});
