import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { addAlternative, approveProduct } from "./journeys";

import { createProject } from "./navigation";

// Filename sorts first: before auth.spec.ts (which enables MFA on the
// seeded user) and before the cumulative per-user throttle builds up.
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

test("phase 11 journey: approve selection -> issue revision -> ready + downloads; axe desktop+360px", async ({
  page,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase11 ${stamp}`;
  const reqName = `E2E Schedule Req ${stamp}`;
  const optionName = `E2E Schedule Option ${stamp}`;
  const revisionTitle = `E2E Revision ${stamp}`;

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  const projectId = await createProject(page, projectName);

  // Requirement + option + approved decision (snapshot source).
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("1");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await page.getByRole("link", { name: reqName }).click();
  await addAlternative(page, optionName);
  await approveProduct(page, optionName);

  // Schedules: create the first one.
  await page.goto(`/projects/${projectId}/schedules`);
  await expect(page.getByRole("heading", { name: "Schedules" })).toBeVisible();
  await page.getByRole("button", { name: "New schedule" }).click();
  const sheet = page.getByRole("dialog", { name: "New schedule" });
  await sheet.getByLabel("Title").fill(revisionTitle);
  await expectNoAxeViolations(page);
  await sheet.getByRole("button", { name: "Create schedule" }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByText(`1. ${revisionTitle}`)).toBeVisible();
  await expect(page.getByRole("link", { name: "Download PDF" })).toHaveCount(0);
  await expect(
    page.getByRole("link", { name: "Download CSV" }).first(),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // Detail page + download actually returns a CSV.
  await page.getByRole("link", { name: `1. ${revisionTitle}` }).click();
  await expect(
    page.getByRole("heading", {
      name: `1. ${revisionTitle}`,
    }),
  ).toBeVisible();
  const csvHref = await page
    .getByRole("link", { name: "Download CSV" })
    .getAttribute("href");
  expect(csvHref).toContain("/schedule-revisions/");
  const csvResponse = await page.request.get(csvHref ?? "");
  expect(csvResponse.status()).toBe(200);
  expect(csvResponse.headers()["content-type"]).toContain("text/csv");
  await expectNoAxeViolations(page);

  // 360px viewport: list still usable, no axe violations.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/schedules`);
  await expect(page.getByText(`1. ${revisionTitle}`)).toBeVisible();
  await expectNoAxeViolations(page);
});
