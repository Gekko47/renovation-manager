import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink, createProject } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

import { addPhoto, inviteBuilder, joinAsBuilder } from "./journeys";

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

test("phase 5 journey: create supplier + branch, edit, archive/restore, axe desktop and 360px", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase5 ${stamp}`;
  const supplierName = `E2E Supplier ${stamp}`;
  const editedSupplierName = `E2E Supplier Edited ${stamp}`;
  const branchName = `E2E Branch ${stamp}`;
  const editedBranchName = `E2E Branch Edited ${stamp}`;
  const supplierPhotoLabel = `Supplier photo ${stamp}`;
  const builderEmail = `supplier-builder-${stamp}@example.com`;
  const builderPassword = "builder-password-12345";

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  const projectId = await createProject(page, projectName);

  // Side-menu navigation exposes Stores (suppliers) to internal members.
  await expect(
    page
      .getByRole("navigation", { name: "Project" })
      .getByRole("link", { name: "Stores", exact: true }),
  ).toBeVisible();
  await clickMenuLink(page, "Stores");
  await expect(
    page.getByRole("heading", { name: "Stores", exact: true }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // Add a store.
  await page.getByRole("button", { name: "Add store" }).click();
  const storeSheet = page.getByRole("dialog", { name: "Add store" });
  await storeSheet.getByLabel("Store name").fill(supplierName);
  await storeSheet.getByLabel("Type of store").selectOption("retailer");
  await storeSheet
    .getByLabel("Website (optional)")
    .fill("https://example.com/supplier");
  await storeSheet.getByLabel("Phone (optional)").fill("0123456789");
  await storeSheet.getByLabel("Email (optional)").fill("sales@example.com");
  await expectNoAxeViolations(page);
  await storeSheet.getByRole("button", { name: "Add store" }).click();
  await expect(storeSheet).toBeHidden();
  const supplierLink = page.getByRole("link", { name: supplierName });
  await expect(supplierLink).toBeVisible();
  await expectNoAxeViolations(page);

  // Search finds it by name.
  await page.getByLabel("Search stores").fill(supplierName);
  await expect(page.getByRole("link", { name: supplierName })).toBeVisible();
  await page.getByLabel("Search stores").fill("");

  // Detail: contact details and safe website link.
  await supplierLink.click();
  await expect(page.getByRole("heading", { name: supplierName })).toBeVisible();
  const supplierId =
    page.url().match(/\/suppliers\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(supplierId).toHaveLength(36);
  await expect(page.getByText("0123456789")).toBeVisible();
  await expect(page.getByText("sales@example.com")).toBeVisible();
  const website = page.getByRole("link", {
    name: "https://example.com/supplier",
  });
  await expect(website).toBeVisible();
  expect(await website.getAttribute("rel")).toContain("noopener");
  await expectNoAxeViolations(page);

  // L7: upload a photo on the store page (creates a supplier media link).
  await page.getByRole("heading", { name: "Photos and files" }).click();
  await addPhoto(page, supplierPhotoLabel);
  await expectNoAxeViolations(page);

  // Add a branch.
  await page.getByRole("heading", { name: "Branches" }).click();
  await page.getByRole("button", { name: "Add branch" }).click();
  const branchSheet = page.getByRole("dialog");
  await branchSheet.getByLabel("Branch name").fill(branchName);
  await branchSheet.getByLabel("Address (optional)").fill("1 Main Street");
  await branchSheet.getByLabel("Phone (optional)").fill("0198765432");
  await branchSheet.getByLabel("Email (optional)").fill("branch@example.com");
  await branchSheet.getByRole("button", { name: "Add branch" }).click();
  await expect(branchSheet).toBeHidden();
  await expect(page.getByText(branchName)).toBeVisible();
  await expect(page.getByText("1 Main Street")).toBeVisible();
  await expectNoAxeViolations(page);

  // Edit it.
  await page.getByRole("button", { name: `Options for ${branchName}` }).click();
  await page.getByRole("menuitem", { name: "Edit branch" }).click();
  await branchSheet.getByLabel("Branch name").fill(editedBranchName);
  await branchSheet.getByRole("button", { name: "Save branch" }).click();
  await expect(branchSheet).toBeHidden();
  await expect(page.getByText(editedBranchName)).toBeVisible();

  // Archive then restore it (hidden until archived branches are shown).
  const branchOptions = page.getByRole("button", {
    name: `Options for ${editedBranchName}`,
  });
  await branchOptions.click();
  await page.getByRole("menuitem", { name: "Archive branch" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Archive branch" }).click();
  await expect(page.getByText(editedBranchName)).toBeHidden();
  await page.getByLabel("Show archived branches").check();
  await branchOptions.click();
  await page.getByRole("menuitem", { name: "Restore branch" }).click();
  await dialog.getByRole("button", { name: "Restore branch" }).click();
  await expect(dialog).toBeHidden();
  await page.getByLabel("Show archived branches").uncheck();
  await expect(page.getByText(editedBranchName)).toBeVisible();

  // Edit the store.
  await page.getByRole("button", { name: "Store options" }).click();
  await page.getByRole("menuitem", { name: "Edit store" }).click();
  await dialog.getByLabel("Store name").fill(editedSupplierName);
  await dialog.getByRole("button", { name: "Save store" }).click();
  await expect(dialog).toBeHidden();
  await expect(
    page.getByRole("heading", { name: editedSupplierName }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // Archive -> archived page stays reachable -> restore.
  await page.getByRole("button", { name: "Store options" }).click();
  await page.getByRole("menuitem", { name: "Archive store" }).click();
  await dialog.getByRole("button", { name: "Archive store" }).click();
  await expect(
    page.getByRole("heading", { name: editedSupplierName }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Restore store" }).click();
  await expect(
    page.getByRole("button", { name: "Store options" }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // L7: external-member denial in a second context (invite builder pattern
  // from a-projects.spec.ts). The builder must see no Stores nav link, no
  // supplier data, and the internal-only forbidden state on both routes.
  await clickMenuLink(page, "Members");
  await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/members/?$`));
  const invitePath = await inviteBuilder(page, builderEmail);

  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await joinAsBuilder(builderPage, invitePath, {
    email: builderEmail,
    password: builderPassword,
    name: "E2E Supplier Builder",
  });
  // No Stores or Store visits nav links for external members.
  await expect(
    builderPage.getByRole("link", { name: "Stores", exact: true }),
  ).toHaveCount(0);
  await expect(
    builderPage.getByRole("link", { name: "Store visits" }),
  ).toHaveCount(0);
  // Directory route: forbidden state, no supplier data.
  await builderPage.goto(`/projects/${projectId}/suppliers`);
  await expect(
    builderPage.getByText(/only visible to the household/),
  ).toBeVisible();
  await expect(builderPage.getByText(editedSupplierName)).toHaveCount(0);
  await expectNoAxeViolations(builderPage);
  // Detail route: same denial, no supplier/branch/photo data.
  await builderPage.goto(`/projects/${projectId}/suppliers/${supplierId}`);
  await expect(
    builderPage.getByText(/only visible to the household/),
  ).toBeVisible();
  await expect(builderPage.getByText(editedSupplierName)).toHaveCount(0);
  await expect(builderPage.getByText(editedBranchName)).toHaveCount(0);
  await expect(builderPage.getByText(supplierPhotoLabel)).toHaveCount(0);
  await builderContext.close();

  // 360px viewport: directory and detail remain usable and axe-clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/suppliers`);
  await expect(
    page.getByRole("heading", { name: "Stores", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: editedSupplierName }),
  ).toBeVisible();
  await expectNoAxeViolations(page);
  await page.getByRole("link", { name: editedSupplierName }).click();
  await expect(
    page.getByRole("heading", { name: editedSupplierName }),
  ).toBeVisible();
  await page.getByRole("heading", { name: "Branches" }).click();
  await expect(page.getByText(editedBranchName)).toBeVisible();
  await expectNoAxeViolations(page);
});
