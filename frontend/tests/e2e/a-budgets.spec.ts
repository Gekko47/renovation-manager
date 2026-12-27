import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink, createProject } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

import {
  addAlternative,
  addStore,
  addStorePrice,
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

async function checkBuilder(
  page: Page,
  browser: import("@playwright/test").Browser,
  projectId: string,
  stamp: number,
  name: string,
  withBudget: boolean,
): Promise<void> {
  await clickMenuLink(page, "Members");
  const email = `${name}-${stamp}@example.com`;
  const invitePath = await inviteBuilder(
    page,
    email,
    withBudget ? ["Can see the budget"] : [],
  );
  const context = await browser.newContext();
  const builderPage = await context.newPage();
  await joinAsBuilder(builderPage, invitePath, {
    email,
    password: "builder-password-12345",
    name: `E2E ${name}`,
  });
  await builderPage.goto(`/projects/${projectId}/budget`);
  if (withBudget) {
    await expect(
      builderPage.getByRole("heading", { name: "Budget", exact: true }),
    ).toBeVisible();
    await expect(builderPage.getByText("30.00").first()).toBeVisible();
    await expect(
      builderPage.getByRole("button", { name: /budget/i }),
    ).toHaveCount(0);
    await expect(builderPage.getByText("internal budget note")).toHaveCount(0);
    await expectNoAxeViolations(builderPage);
  } else {
    await expect(
      builderPage.getByText("The budget has not been shared with you."),
    ).toBeVisible();
    await expect(
      builderPage
        .getByRole("navigation", { name: "Project" })
        .getByRole("link", { name: "Budget" }),
    ).toHaveCount(0);
  }
  await context.close();
}

test("phase 10 journey 4b: allocation -> estimate -> approve priced option -> forecast; builder gating; axe desktop+360px", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase10 ${stamp}`;
  const supplierName = `E2E Budget Supplier ${stamp}`;
  const reqName = `E2E Budget Req ${stamp}`;
  const optionName = `E2E Budget Option ${stamp}`;

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  const projectId = await createProject(page, projectName);

  // Supplier (needed for the priced offer later).
  await addStore(page, projectId, supplierName);

  // Requirement qty 2 with estimated unit cost 10 -> estimated forecast 20.00.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("2");
  await page.getByText("More details").click();
  await page.getByLabel(/Estimated unit cost/).fill("10");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();

  // Set the project allocation (1000) with an internal note.
  await page.goto(`/projects/${projectId}/budget`);
  await expect(
    page.getByRole("heading", { name: "Budget", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("20.00").first()).toBeVisible();
  await page.getByRole("button", { name: "Set total budget" }).click();
  const sheet = page.getByRole("dialog");
  await sheet.getByLabel("Amount (GBP)").fill("1000");
  await sheet.getByLabel("Notes (optional)").fill("internal budget note");
  await sheet.getByRole("button", { name: "Save budget" }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByText("1,000.00").first()).toBeVisible();
  await expect(page.getByText("Amounts in GBP, inc. tax.")).toBeVisible();
  await expectNoAxeViolations(page);

  // Priced option (15 GBP) -> propose + approve.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("link", { name: reqName }).click();
  await addAlternative(page, optionName);
  await page.getByRole("link", { name: optionName }).click();
  await addStorePrice(page, supplierName, "15");

  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("link", { name: reqName }).click();
  await approveProduct(page, optionName);

  // Budget now reflects the approved portion: 2 x 15 = 30.00 forecast.
  await page.goto(`/projects/${projectId}/budget`);
  await expect(
    page.getByRole("heading", { name: "Budget", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("30.00").first()).toBeVisible();
  await expect(page.getByText("1,000.00").first()).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px: budget page still usable + axe clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await expect(
    page.getByRole("heading", { name: "Budget", exact: true }),
  ).toBeVisible();
  await expectNoAxeViolations(page);
  await page.setViewportSize({ width: 1280, height: 800 });

  // Builder WITH can_view_budget sees the budget read-only (notes stripped);
  // builder WITHOUT is denied and has no Budget nav link.
  await checkBuilder(page, browser, projectId, stamp, "budget-builder", true);
  await checkBuilder(page, browser, projectId, stamp, "budget-denied", false);
});
