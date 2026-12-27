import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { addAlternative, addStore, addStorePrice } from "./journeys";

import { createProject } from "./navigation";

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
  const projectId = await createProject(page, projectName, { currency: "EUR" });

  // Supplier (needed for the offer form's supplier select).
  await addStore(page, projectId, supplierName);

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
  const sheet = page.getByRole("dialog", { name: "Add alternative" });
  await sheet.getByLabel("Product name").fill(optionOne);
  await sheet.getByLabel("Manufacturer").fill("Acme Timber");
  await sheet.getByText("Codes, colour and material").click();
  await sheet.getByLabel("Barcode").fill("5901234123457");
  await sheet.getByText("Size and specifications").click();
  await sheet.getByRole("button", { name: "Add specification" }).click();
  await sheet.getByLabel("Specification 1", { exact: true }).fill("Length");
  await sheet.getByLabel("Value 1").fill("2000");
  await sheet.getByLabel("Unit 1").fill("mm");
  await expectNoAxeViolations(page);
  await sheet.getByRole("button", { name: "Add alternative" }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByRole("link", { name: optionOne })).toBeVisible();
  await expectNoAxeViolations(page);

  await addAlternative(page, optionTwo);

  // Option detail: create an offer (first offer auto-preferred) and append a price.
  await page.getByRole("link", { name: optionOne }).click();
  await expect(page.getByRole("heading", { name: optionOne })).toBeVisible();
  const optId = page.url().match(/\/options\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(optId).toHaveLength(36);
  await expect(page.getByText("2000 mm")).toBeVisible();
  await expectNoAxeViolations(page);

  await addStorePrice(page, supplierName, "120");
  await expect(page.getByText("120.00 EUR inc. tax")).toBeVisible();
  await expectNoAxeViolations(page);

  // A new price takes over; the earlier one is kept.
  await page.getByRole("button", { name: "New price" }).click();
  const price = page.getByRole("dialog", { name: "New price" });
  await price.getByLabel("Price per unit").fill("110");
  await expectNoAxeViolations(page);
  await price.getByRole("button", { name: "Add price" }).click();
  await expect(price).toBeHidden();
  await expect(page.getByText("110.00 EUR inc. tax")).toBeVisible();
  await page.getByText("Earlier prices (1)").click();
  await expect(page.getByText("120.00 EUR inc. tax")).toBeVisible();

  // Comparison: backend-computed totals, unpriced badge for the second option.
  await page.goto(`/projects/${projectId}/requirements/${reqId}/compare`);
  await expect(
    page.getByRole("heading", { name: "Compare alternatives" }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Comparison table" }),
  ).toBeVisible();
  await expect(page.getByText("220.00 EUR")).toBeVisible();
  await expect(page.getByText("No price yet").first()).toBeVisible();
  await expectNoAxeViolations(page);

  // Reject the second option (reason dialog states the consequence), then restore it.
  await page.getByRole("link", { name: optionTwo }).click();
  await expect(page.getByRole("heading", { name: optionTwo })).toBeVisible();
  await page.getByRole("button", { name: "Alternative options" }).click();
  await page.getByRole("menuitem", { name: "Reject" }).click();
  const rejectDialog = page.getByRole("dialog");
  await expect(rejectDialog).toContainText(
    "hidden from the list and the comparison",
  );
  await rejectDialog.getByLabel("Reason (optional)").fill("too expensive");
  await rejectDialog.getByRole("button", { name: "Reject" }).click();
  await expect(rejectDialog).toBeHidden();
  await expect(page.getByText(/too expensive/)).toBeVisible();
  await expectNoAxeViolations(page);

  await page.getByRole("button", { name: "Alternative options" }).click();
  await page.getByRole("menuitem", { name: "Consider again" }).click();
  await expect(page.getByRole("button", { name: "Shortlist" })).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px viewport: comparison picker + table and option detail remain usable and axe-clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/requirements/${reqId}/compare`);
  await expect(
    page.getByRole("heading", { name: "Compare alternatives" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: optionOne })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Comparison table" }),
  ).toBeVisible();
  await expectNoAxeViolations(page);
  await page.goto(`/projects/${projectId}/options/${optId}`);
  await expect(page.getByRole("heading", { name: optionOne })).toBeVisible();
  await expect(page.getByText("110.00 EUR inc. tax")).toBeVisible();
  await expectNoAxeViolations(page);
});
