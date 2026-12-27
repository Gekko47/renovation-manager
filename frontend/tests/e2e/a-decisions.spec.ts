import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink, createProject } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

import {
  addAlternative,
  approveProduct,
  inviteBuilder,
  joinAsBuilder,
} from "./journeys";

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
  const projectId = await createProject(page, projectName);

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
  await addAlternative(page, optionName);

  // Choosing says which product, and takes effect in one step for an approver.
  await approveProduct(page, optionName);
  await expectNoAxeViolations(page);

  // Internal + shared comments on the requirement.
  await page.getByRole("heading", { name: "Comments" }).click();
  await expect(page.getByRole("radio", { name: "Only us" })).toBeChecked();
  await page.getByLabel("Add a comment").fill(internalComment);
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(page.getByLabel("Add a comment")).toHaveValue("");
  await expect(page.getByText(internalComment, { exact: true })).toBeVisible();
  await page.getByLabel("Add a comment").fill(sharedComment);
  await page
    .getByRole("radio", { name: "Builders and viewers too" })
    .check({ force: true });
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(page.getByLabel("Add a comment")).toHaveValue("");
  await expect(page.getByText(sharedComment, { exact: true })).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px viewport: requirement detail still usable + axe clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await expect(
    page.getByRole("heading", { name: "Decision", exact: true }),
  ).toBeVisible();
  await expectNoAxeViolations(page);
  await page.setViewportSize({ width: 1280, height: 800 });

  // Builder: sees approved selection + shared comment only, no Decisions section.
  await clickMenuLink(page, "Members");
  const invitePath = await inviteBuilder(page, builderEmail);

  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await joinAsBuilder(builderPage, invitePath, {
    email: builderEmail,
    password: builderPassword,
    name: "E2E Decision Builder",
  });

  await builderPage.goto(`/projects/${projectId}/requirements`);
  await expect(builderPage.getByRole("link", { name: reqName })).toBeVisible();
  await builderPage.getByRole("link", { name: reqName }).click();
  await expect(
    builderPage.getByRole("heading", { name: "Decision", exact: true }),
  ).toHaveCount(0);
  await builderPage.getByRole("heading", { name: "Comments" }).click();
  await expect(builderPage.getByText(sharedComment)).toBeVisible();
  await expect(builderPage.getByText(internalComment)).toHaveCount(0);
  await expectNoAxeViolations(builderPage);
  await builderContext.close();
});
