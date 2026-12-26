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

async function inviteBuilder(
  page: Page,
  browser: import("@playwright/test").Browser,
  projectId: string,
  stamp: number,
  name: string,
  withBudget: boolean,
): Promise<void> {
  await clickMenuLink(page, "Members");
  const email = `${name}-${stamp}@example.com`;
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Role", { exact: true }).selectOption("builder");
  const budgetFlag = page.getByLabel(/Can view budget/);
  if (withBudget) {
    await budgetFlag.check();
  } else if (await budgetFlag.isChecked()) {
    await budgetFlag.uncheck();
  }
  await page.getByRole("button", { name: "Send invitation" }).click();
  const linkBox = page.getByTestId("invitation-link");
  await expect(linkBox).toBeVisible();
  const linkText = (
    (await linkBox.locator("p").nth(1).textContent()) ?? ""
  ).trim();
  const invitePath = linkText.match(/\/invite\/[^\s]+/)?.[0] ?? "";
  expect(invitePath).toContain("/invite/");

  const context = await browser.newContext();
  const builderPage = await context.newPage();
  await builderPage.goto(invitePath);
  await builderPage.getByLabel("Display name").fill(`E2E ${name}`);
  await builderPage.getByLabel("Password").fill("builder-password-12345");
  await builderPage
    .getByRole("button", { name: "Accept invitation and create account" })
    .click();
  await expect(builderPage).toHaveURL(/\/login\/?\?next=/);
  await builderPage.getByLabel("Email").fill(email);
  await builderPage.getByLabel("Password").fill("builder-password-12345");
  await builderPage.getByRole("button", { name: "Sign in" }).click();
  await expect(builderPage).toHaveURL(
    new RegExp(`/projects/${projectId}/requirements/?$`),
  );
  await builderPage.goto(`/projects/${projectId}/budget`);
  if (withBudget) {
    await expect(
      builderPage.getByRole("heading", { name: "Budget" }),
    ).toBeVisible();
    await expect(builderPage.getByText("30.00").first()).toBeVisible();
    await expect(
      builderPage.getByRole("button", { name: "Save allocation" }),
    ).toHaveCount(0);
    await expect(builderPage.getByText("internal budget note")).toHaveCount(0);
    await expectNoAxeViolations(builderPage);
  } else {
    await expect(
      builderPage.getByText(/do not have permission/i),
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
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Supplier (needed for the priced offer later).
  await page.goto(`/projects/${projectId}/suppliers`);
  await page.getByRole("button", { name: "Add store" }).click();
  await page.getByLabel("Supplier name").fill(supplierName);
  await page
    .getByLabel("Supplier type", { exact: true })
    .selectOption("retailer");
  await page.getByRole("button", { name: "Create supplier" }).click();
  await expect(page.getByRole("link", { name: supplierName })).toBeVisible();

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
  await expect(page.getByRole("heading", { name: "Budget" })).toBeVisible();
  await expect(page.getByText("20.00").first()).toBeVisible();
  await page.getByLabel("Amount", { exact: true }).fill("1000");
  await page.getByLabel("Notes", { exact: true }).fill("internal budget note");
  await page.getByRole("button", { name: "Save allocation" }).click();
  await expect(page.getByText("1,000.00").first()).toBeVisible();
  await expect(page.getByText("Amounts in GBP, inc. tax.")).toBeVisible();
  await expectNoAxeViolations(page);

  // Priced option (15 GBP) -> propose + approve.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("link", { name: reqName }).click();
  await page.getByRole("button", { name: "Add alternative" }).click();
  await page.getByLabel("Alternative name").fill(optionName);
  await page.getByRole("button", { name: "Create alternative" }).click();
  await expect(page.getByRole("link", { name: optionName })).toBeVisible();
  await page.getByRole("link", { name: optionName }).click();
  await page
    .getByLabel("Supplier", { exact: true })
    .selectOption({ label: supplierName });
  await page.getByRole("button", { name: "Create offer" }).click();
  await page.getByLabel("Amount").fill("15");
  await page.getByLabel("Currency").fill("GBP");
  await page.getByRole("button", { name: "Add price" }).click();

  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("link", { name: reqName }).click();
  await page.getByLabel("Option", { exact: true }).selectOption({ index: 1 });
  await page.getByRole("button", { name: "Propose decision" }).click();
  await expect(page.getByText(/proposed/).first()).toBeVisible();
  await page.getByRole("button", { name: "Approve" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve decision" })
    .click();
  await expect(page.getByText(/approved/).first()).toBeVisible();

  // Budget now reflects the approved portion: 2 x 15 = 30.00 forecast.
  await page.goto(`/projects/${projectId}/budget`);
  await expect(page.getByRole("heading", { name: "Budget" })).toBeVisible();
  await expect(page.getByText("30.00").first()).toBeVisible();
  await expect(page.getByText("1,000.00").first()).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px: budget page still usable + axe clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await expect(page.getByRole("heading", { name: "Budget" })).toBeVisible();
  await expectNoAxeViolations(page);
  await page.setViewportSize({ width: 1280, height: 800 });

  // Builder WITH can_view_budget sees the budget read-only (notes stripped);
  // builder WITHOUT is denied and has no Budget nav link.
  await inviteBuilder(page, browser, projectId, stamp, "budget-builder", true);
  await inviteBuilder(page, browser, projectId, stamp, "budget-denied", false);
});
