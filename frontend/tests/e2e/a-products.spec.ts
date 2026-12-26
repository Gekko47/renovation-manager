import AxeBuilder from "@axe-core/playwright";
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

test("phase 6 journey 2: add options, offer + price, compare, reject, restore, axe desktop and 360px", async ({
  page,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase6 ${stamp}`;
  const supplierName = `E2E Supplier ${stamp}`;
  const reqName = `E2E Worktop ${stamp}`;
  const optionOne = `E2E Oak Option ${stamp}`;
  const optionTwo = `E2E Pine Option ${stamp}`;

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByLabel("Currency (optional)").fill("EUR");
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Supplier (needed for the offer form's supplier select).
  await page.goto(`/projects/${projectId}/suppliers`);
  await page.getByRole("button", { name: "Add store" }).click();
  await page.getByLabel("Supplier name").fill(supplierName);
  await page
    .getByLabel("Supplier type", { exact: true })
    .selectOption("retailer");
  await page.getByRole("button", { name: "Create supplier" }).click();
  await expect(page.getByRole("link", { name: supplierName })).toBeVisible();

  // Requirement.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("2");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  const reqId = page.url().match(/\/requirements\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(reqId).toHaveLength(36);

  // Options section on the requirement detail: add two options (first with a specification).
  await expect(
    page.getByRole("heading", { name: "Alternatives" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Add alternative" }).click();
  await page.getByLabel("Alternative name").fill(optionOne);
  await page.getByLabel("Manufacturer (optional)").fill("Acme Timber");
  await page.getByLabel("Barcode (optional)").fill("5901234123457");
  await page.getByRole("button", { name: "Add specification" }).click();
  await page.getByLabel("Specification name 1").fill("Length");
  await page.getByLabel("Specification value 1").fill("2000");
  await page.getByLabel("Specification unit 1 (optional)").fill("mm");
  await page.getByRole("button", { name: "Create alternative" }).click();
  await expect(page.getByRole("link", { name: optionOne })).toBeVisible();
  await expectNoAxeViolations(page);

  await page.getByRole("button", { name: "Add alternative" }).click();
  await page.getByLabel("Alternative name").fill(optionTwo);
  await page.getByLabel("Manufacturer (optional)").fill("Pine Co");
  await page.getByRole("button", { name: "Create alternative" }).click();
  await expect(page.getByRole("link", { name: optionTwo })).toBeVisible();

  // Option detail: create an offer (first offer auto-preferred) and append a price.
  await page.getByRole("link", { name: optionOne }).click();
  await expect(page.getByRole("heading", { name: optionOne })).toBeVisible();
  const optId = page.url().match(/\/options\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(optId).toHaveLength(36);
  await expect(page.getByText("Length: 2000 mm")).toBeVisible();
  await expectNoAxeViolations(page);

  await page
    .getByLabel("Supplier", { exact: true })
    .selectOption({ label: supplierName });
  await page.getByLabel("Availability").selectOption("in_stock");
  await page.getByRole("button", { name: "Create offer" }).click();
  await expect(page.getByText("Preferred").first()).toBeVisible();
  await expectNoAxeViolations(page);

  await page.getByLabel("Amount").fill("120");
  await page.getByLabel("Currency").fill("EUR");
  await page.getByRole("button", { name: "Add price" }).click();
  await expect(page.getByText(/120\.0000 EUR \(inc\. tax\)/)).toBeVisible();
  await expect(page.getByText(/captured/)).toBeVisible();
  await expectNoAxeViolations(page);

  // Comparison: backend-computed totals, unpriced badge for the second option.
  await page.goto(`/projects/${projectId}/requirements/${reqId}/compare`);
  await expect(
    page.getByRole("heading", {
      name: new RegExp(`Compare alternatives — ${reqName}`),
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Comparison table" }),
  ).toBeVisible();
  await expect(page.getByText(/EUR \(inc\. tax\)/).first()).toBeVisible();
  await expect(page.getByText("Unpriced").first()).toBeVisible();
  await expectNoAxeViolations(page);

  // Reject the second option (reason dialog states the consequence), then restore it.
  await page.getByRole("link", { name: optionTwo }).click();
  await expect(page.getByRole("heading", { name: optionTwo })).toBeVisible();
  await page.getByLabel("Reason (optional)").fill("too expensive");
  await page.getByRole("button", { name: "Reject" }).click();
  const rejectDialog = page.getByRole("dialog");
  await expect(rejectDialog).toBeVisible();
  await expect(rejectDialog).toContainText(
    "hides this alternative from comparisons by default",
  );
  await rejectDialog.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("too expensive")).toBeVisible();
  await expectNoAxeViolations(page);

  await page.getByRole("button", { name: "Restore to candidate" }).click();
  const restoreDialog = page.getByRole("dialog");
  await expect(restoreDialog).toBeVisible();
  await restoreDialog
    .getByRole("button", { name: "Restore to candidate" })
    .click();
  await expect(page.getByRole("button", { name: "Shortlist" })).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px viewport: comparison picker + table and option detail remain usable and axe-clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/requirements/${reqId}/compare`);
  await expect(
    page.getByRole("heading", {
      name: new RegExp(`Compare alternatives — ${reqName}`),
    }),
  ).toBeVisible();
  await expect(page.getByLabel(optionOne)).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Comparison table" }),
  ).toBeVisible();
  await expectNoAxeViolations(page);
  await page.goto(`/projects/${projectId}/options/${optId}`);
  await expect(page.getByRole("heading", { name: optionOne })).toBeVisible();
  await expect(page.getByText(/120\.0000 EUR \(inc\. tax\)/)).toBeVisible();
  await expectNoAxeViolations(page);
});
