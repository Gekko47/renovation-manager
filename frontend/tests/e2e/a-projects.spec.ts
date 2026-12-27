import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink, createProject, openAccountMenu } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

import { inviteBuilder, joinAsBuilder, removeMember } from "./journeys";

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

  const projectId = await createProject(page, projectName);
  // The shell names the project; the rooms page starts with its own title.
  await expect(
    page.getByRole("navigation", { name: "Breadcrumb" }).getByText(projectName),
  ).toBeVisible();

  // Owner invites a builder from the Members page.
  await clickMenuLink(page, "Members");
  await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/members/?$`));
  await expectNoAxeViolations(page);

  const invitePath = await inviteBuilder(page, builderEmail);

  // Second browser context: builder accepts as a new account.
  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await joinAsBuilder(builderPage, invitePath, {
    email: builderEmail,
    password: builderPassword,
    name: "E2E Builder",
  });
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
  await removeMember(page, builderEmail);

  // Builder's next navigation to the project is denied (404 state).
  await builderPage.goto(`/projects/${projectId}`);
  await expect(builderPage.getByRole("heading", { name: "Project not found" })).toBeVisible();

  await builderContext.close();
});
