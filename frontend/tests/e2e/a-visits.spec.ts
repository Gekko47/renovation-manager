import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink, createProject } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

import { addPhoto, addStore, inviteBuilder, joinAsBuilder } from "./journeys";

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

test("phase 7 journey: start a visit from the store page, survive reload, photo, finish with follow-up, archive, builder denial, axe", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase7 ${stamp}`;
  const supplierName = `E2E Visit Supplier ${stamp}`;
  const reqName = `E2E Visit Req ${stamp}`;
  const visitNote = `Discussed prices ${stamp}`;
  const actionDescription = `Send quote ${stamp}`;
  const photoLabel = `Visit photo ${stamp}`;
  const builderEmail = `visit-builder-${stamp}@example.com`;
  const builderPassword = "builder-password-12345";

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  const projectId = await createProject(page, projectName);

  // Supplier (needed for the log-a-visit shortcut).
  await addStore(page, projectId, supplierName);

  // Something to look for.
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
  // Log a visit via the supplier-page shortcut (prefills ?supplier=).
  await page.goto(`/projects/${projectId}/suppliers`);
  await page.getByRole("link", { name: supplierName }).click();
  await expect(page.getByRole("heading", { name: supplierName })).toBeVisible();
  await page.getByRole("button", { name: "Start a visit here" }).click();
  const sheet = page.getByRole("dialog", { name: "Start a store visit" });
  await expect(
    sheet.getByRole("heading", {
      name: `What are you looking for at ${supplierName}?`,
    }),
  ).toBeVisible();
  await sheet.getByRole("checkbox", { name: reqName }).check({ force: true });
  await sheet.getByText("Date and branch").click();
  await sheet.getByLabel("Visited on").fill("2026-01-15");
  await expectNoAxeViolations(page);

  // A reload keeps what was chosen.
  await page.reload();
  await expect(sheet.getByRole("checkbox", { name: reqName })).toBeChecked();
  await sheet.getByRole("button", { name: "Start visit" }).click();
  await expect(page).toHaveURL(
    new RegExp(`/projects/${projectId}/visits/[0-9a-f-]{36}`),
  );
  const productForm = page.getByRole("dialog", { name: "Add product" });
  await expect(productForm.getByRole("radio", { name: reqName })).toBeChecked();
  await expectNoAxeViolations(page);
  await productForm.getByRole("button", { name: "Close" }).click();
  await expect(page.getByRole("heading", { name: supplierName })).toBeVisible();
  await expect(page.getByText("15 Jan 2026").first()).toBeVisible();
  await expect(
    page.getByRole("link", { name: reqName, exact: true }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // Photo of the store itself.
  await page.getByRole("heading", { name: "Photos of the store" }).click();
  await addPhoto(page, photoLabel);
  await expectNoAxeViolations(page);

  // Finish with a note and a follow-up, then complete the follow-up.
  await page.getByRole("button", { name: "Finish visit" }).click();
  const finish = page.getByRole("dialog", { name: "Finish visit" });
  await finish.getByLabel("Notes (optional)").fill(visitNote);
  await finish
    .getByLabel("Anything to follow up? (optional)")
    .fill(actionDescription);
  await expectNoAxeViolations(page);
  await finish.getByRole("button", { name: "Finish visit" }).click();
  await expect(
    page.getByRole("heading", { name: "January 2026" }),
  ).toBeVisible();
  await page.getByRole("link", { name: supplierName }).click();
  await expect(page.getByText(visitNote)).toBeVisible();
  await page
    .getByRole("button", { name: `Mark as done: ${actionDescription}` })
    .click();
  await expect(page.getByText(/^Done /)).toBeVisible();

  // Archive -> restore round trip on the visit.
  await page.getByRole("button", { name: "Visit options" }).click();
  await page.getByRole("menuitem", { name: "Archive visit" }).click();
  const archiveDialog = page.getByRole("dialog");
  await archiveDialog.getByRole("button", { name: "Archive visit" }).click();
  await page.getByRole("button", { name: "Restore visit" }).click();
  await expect(
    page.getByRole("button", { name: "Add product", exact: true }),
  ).toBeVisible();

  // Builder denial in a second context (invite pattern from a-suppliers).
  await clickMenuLink(page, "Members");
  const invitePath = await inviteBuilder(page, builderEmail);

  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await joinAsBuilder(builderPage, invitePath, {
    email: builderEmail,
    password: builderPassword,
    name: "E2E Visit Builder",
  });
  await expect(
    builderPage.getByRole("link", { name: "Store visits" }),
  ).toHaveCount(0);
  await builderPage.goto(`/projects/${projectId}/visits`);
  await expect(builderPage.getByText(/only visible to internal/)).toBeVisible();
  await expect(builderPage.getByText(visitNote)).toHaveCount(0);
  await expect(builderPage.getByText(actionDescription)).toHaveCount(0);
  await expectNoAxeViolations(builderPage);
  await builderContext.close();

  // 360px viewport: list and detail remain usable and axe-clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/visits`);
  await expect(
    page.getByRole("heading", { name: "Store visits" }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: supplierName }).first(),
  ).toBeVisible();
  await expectNoAxeViolations(page);
  await page.getByRole("link", { name: supplierName }).first().click();
  await expect(page.getByText(actionDescription)).toBeVisible();
  await expectNoAxeViolations(page);
});
