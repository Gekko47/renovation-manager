import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

// Filename sorts before auth.spec.ts (which enables MFA on the seeded user).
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

test("phase 8 journey: propose -> approve -> approved visible; builder sees approved + shared only; axe desktop+360px", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase8 ${stamp}`;
  const reqName = `E2E Decision Req ${stamp}`;
  const optionName = `E2E Decision Option ${stamp}`;
  const internalComment = `internal only ${stamp}`;
  const sharedComment = `shared with builder ${stamp}`;
  const builderEmail = `decision-builder-${stamp}@example.com`;
  const builderPassword = "builder-password-12345";

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Requirement + option.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("1");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await page.getByRole("link", { name: reqName }).click();
  await expect(
    page.getByRole("heading", { name: "Alternatives" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Add alternative" }).click();
  await page.getByLabel("Alternative name").fill(optionName);
  await page.getByRole("button", { name: "Create alternative" }).click();
  await expect(page.getByRole("link", { name: optionName })).toBeVisible();

  // Propose a decision for the option.
  await expect(page.getByRole("heading", { name: "Decisions" })).toBeVisible();
  await page.getByLabel("Option", { exact: true }).selectOption({ index: 1 });
  await page.getByRole("button", { name: "Propose decision" }).click();
  await expect(page.getByText(/proposed/).first()).toBeVisible();
  await expectNoAxeViolations(page);

  // Approve via the confirmation dialog.
  await page.getByRole("button", { name: "Approve" }).click();
  const approveDialog = page.getByRole("dialog");
  await expect(approveDialog).toBeVisible();
  await approveDialog.getByRole("button", { name: "Approve decision" }).click();
  await expect(page.getByText(/approved/).first()).toBeVisible();
  await expect(page.getByText("approved").first()).toBeVisible();
  await expectNoAxeViolations(page);

  // Internal + shared comments on the requirement.
  await page.getByLabel("Add a comment").fill(internalComment);
  await page
    .getByRole("region", { name: "Comments" })
    .getByLabel("Visibility")
    .selectOption("internal");
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(page.getByText(internalComment).first()).toBeVisible();
  await page.getByLabel("Add a comment").fill(sharedComment);
  await page
    .getByRole("region", { name: "Comments" })
    .getByLabel("Visibility")
    .selectOption("shared");
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(page.getByText(sharedComment).first()).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px viewport: requirement detail still usable + axe clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await expect(page.getByRole("heading", { name: "Decisions" })).toBeVisible();
  await expectNoAxeViolations(page);
  await page.setViewportSize({ width: 1280, height: 800 });

  // Builder: sees approved selection + shared comment only, no Decisions section.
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

  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await builderPage.goto(invitePath);
  await expect(
    builderPage.getByRole("heading", { name: "Accept invitation" }),
  ).toBeVisible();
  await builderPage.getByLabel("Display name").fill("E2E Decision Builder");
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

  await builderPage.goto(`/projects/${projectId}/requirements`);
  await expect(builderPage.getByRole("link", { name: reqName })).toBeVisible();
  await builderPage.getByRole("link", { name: reqName }).click();
  await expect(
    builderPage.getByRole("heading", { name: "Decisions" }),
  ).toHaveCount(0);
  await expect(builderPage.getByText(sharedComment)).toBeVisible();
  await expect(builderPage.getByText(internalComment)).toHaveCount(0);
  await expectNoAxeViolations(builderPage);
  await builderContext.close();
});
