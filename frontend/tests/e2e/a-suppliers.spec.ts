import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

// Filename sorts before auth.spec.ts (which enables MFA on the seeded user).
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";

// 8x6 red PNG generated with Pillow (valid CRCs; verify() must pass).
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAGCAIAAABxZ0isAAAAEklEQVR4nGP8z4AdMOEQp4sEAJiFAQtsMIKbAAAAAElFTkSuQmCC",
  "base64",
);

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
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Side-menu navigation exposes Stores (suppliers) to internal members.
  await expect(
    page
      .getByRole("navigation", { name: "Project" })
      .getByRole("link", { name: "Stores", exact: true }),
  ).toBeVisible();
  await clickMenuLink(page, "Stores");
  await expect(page.getByRole("heading", { name: "Suppliers" })).toBeVisible();
  await expectNoAxeViolations(page);

  // Create a supplier.
  await page.getByRole("button", { name: "Add store" }).click();
  await page.getByLabel("Supplier name").fill(supplierName);
  await page
    .getByLabel("Supplier type", { exact: true })
    .selectOption("retailer");
  await page
    .getByLabel("Website (optional)")
    .fill("https://example.com/supplier");
  await page.getByLabel("Phone (optional)").fill("0123456789");
  await page.getByLabel("Email (optional)").fill("sales@example.com");
  await page.getByRole("button", { name: "Create supplier" }).click();
  const supplierLink = page.getByRole("link", { name: supplierName });
  await expect(supplierLink).toBeVisible();
  await expectNoAxeViolations(page);

  // Search finds it by name.
  await page.getByLabel("Search suppliers").fill(supplierName);
  await expect(page.getByRole("link", { name: supplierName })).toBeVisible();
  await page.getByLabel("Search suppliers").fill("");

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

  // L7: upload a photo on the supplier detail (creates a supplier media link).
  await page
    .getByLabel("File")
    .setInputFiles({ name: "photo.png", mimeType: "image/png", buffer: PNG });
  await page.getByLabel("Label").fill(supplierPhotoLabel);
  await page.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(page.getByText(supplierPhotoLabel)).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Download" }).first(),
  ).toBeVisible({ timeout: 15_000 });
  await expectNoAxeViolations(page);

  // Create a branch.
  await page.getByLabel("Branch name").fill(branchName);
  await page.locator("#branch-address").fill("1 Main Street");
  await page.locator("#branch-phone").fill("0198765432");
  await page.locator("#branch-email").fill("branch@example.com");
  await page.getByRole("button", { name: "Create branch" }).click();
  await expect(page.getByText(branchName)).toBeVisible();
  await expect(page.getByText("1 Main Street")).toBeVisible();
  await expectNoAxeViolations(page);

  // Edit the branch inline.
  await page.getByRole("button", { name: "Edit branch" }).click();
  await page
    .locator(`#branch-name-edit-branch-1, input[id^="branch-name-edit-"]`)
    .first()
    .fill(editedBranchName);
  await page.getByRole("button", { name: "Save branch" }).click();
  await expect(page.getByText(editedBranchName)).toBeVisible();

  // Archive then restore the branch (archived hidden until toggle).
  await page.getByRole("button", { name: "Archive branch" }).click();
  const branchArchiveDialog = page.getByRole("dialog");
  await expect(branchArchiveDialog).toBeVisible();
  await branchArchiveDialog
    .getByRole("button", { name: "Archive branch" })
    .click();
  await expect(page.getByText(editedBranchName)).toBeHidden();
  await page.getByLabel(/Show archived branches/).check();
  await expect(page.getByText(editedBranchName)).toBeVisible();
  await page.getByRole("button", { name: "Restore branch" }).click();
  const branchRestoreDialog = page.getByRole("dialog");
  await expect(branchRestoreDialog).toBeVisible();
  await branchRestoreDialog
    .getByRole("button", { name: "Restore branch" })
    .click();
  await page.getByLabel(/Show archived branches/).uncheck();
  await expect(page.getByText(editedBranchName)).toBeVisible();

  // Edit the supplier.
  await page.locator("#supplier-name-edit").fill(editedSupplierName);
  await page.getByRole("button", { name: "Save supplier" }).click();
  await expect(
    page.getByRole("heading", { name: editedSupplierName }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // Archive -> archived detail stays reachable -> restore.
  await page.getByRole("button", { name: "Archive supplier" }).click();
  const archiveDialog = page.getByRole("dialog");
  await expect(archiveDialog).toBeVisible();
  await archiveDialog.getByRole("button", { name: "Archive supplier" }).click();
  await expect(
    page.getByRole("button", { name: "Restore supplier" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: editedSupplierName }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Restore supplier" }).click();
  const restoreDialog = page.getByRole("dialog");
  await expect(restoreDialog).toBeVisible();
  await restoreDialog.getByRole("button", { name: "Restore supplier" }).click();
  await expect(
    page.getByRole("button", { name: "Archive supplier" }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // L7: external-member denial in a second context (invite builder pattern
  // from a-projects.spec.ts). The builder must see no Stores nav link, no
  // supplier data, and the internal-only forbidden state on both routes.
  await clickMenuLink(page, "Members");
  await expect(page).toHaveURL(new RegExp(`/projects/${projectId}/members/?$`));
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
  await builderPage.getByLabel("Display name").fill("E2E Supplier Builder");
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
  // No Stores or Store visits nav links for external members.
  await expect(
    builderPage.getByRole("link", { name: "Stores", exact: true }),
  ).toHaveCount(0);
  await expect(
    builderPage.getByRole("link", { name: "Store visits" }),
  ).toHaveCount(0);
  // Directory route: forbidden state, no supplier data.
  await builderPage.goto(`/projects/${projectId}/suppliers`);
  await expect(builderPage.getByText(/only visible to internal/)).toBeVisible();
  await expect(builderPage.getByText(editedSupplierName)).toHaveCount(0);
  await expectNoAxeViolations(builderPage);
  // Detail route: same denial, no supplier/branch/photo data.
  await builderPage.goto(`/projects/${projectId}/suppliers/${supplierId}`);
  await expect(builderPage.getByText(/only visible to internal/)).toBeVisible();
  await expect(builderPage.getByText(editedSupplierName)).toHaveCount(0);
  await expect(builderPage.getByText(editedBranchName)).toHaveCount(0);
  await expect(builderPage.getByText(supplierPhotoLabel)).toHaveCount(0);
  await builderContext.close();

  // 360px viewport: directory and detail remain usable and axe-clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/suppliers`);
  await expect(page.getByRole("heading", { name: "Suppliers" })).toBeVisible();
  await expect(
    page.getByRole("link", { name: editedSupplierName }),
  ).toBeVisible();
  await expectNoAxeViolations(page);
  await page.getByRole("link", { name: editedSupplierName }).click();
  await expect(
    page.getByRole("heading", { name: editedSupplierName }),
  ).toBeVisible();
  await expect(page.getByText(editedBranchName)).toBeVisible();
  await expectNoAxeViolations(page);
});
