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

test("phase 7 journey: log visit from supplier page, link requirement+option, action complete, photo, builder denial, axe", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase7 ${stamp}`;
  const supplierName = `E2E Visit Supplier ${stamp}`;
  const reqName = `E2E Visit Req ${stamp}`;
  const optionName = `E2E Visit Option ${stamp}`;
  const visitNote = `Discussed prices ${stamp}`;
  const actionDescription = `Send quote ${stamp}`;
  const photoLabel = `Visit photo ${stamp}`;
  const builderEmail = `visit-builder-${stamp}@example.com`;
  const builderPassword = "builder-password-12345";

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Supplier (needed for the log-a-visit shortcut).
  await page.goto(`/projects/${projectId}/suppliers`);
  await page.getByRole("button", { name: "Add store" }).click();
  await page.getByLabel("Supplier name").fill(supplierName);
  await page
    .getByLabel("Supplier type", { exact: true })
    .selectOption("retailer");
  await page.getByRole("button", { name: "Create supplier" }).click();
  const supplierLink = page.getByRole("link", { name: supplierName });
  await expect(supplierLink).toBeVisible();
  const supplierHref = await supplierLink.getAttribute("href");
  const supplierId = supplierHref
    ? (new URL(supplierHref, "http://localhost").pathname.match(
        /\/suppliers\/([0-9a-f-]{36})/,
      )?.[1] ?? "")
    : "";

  // Requirement + option (needed for linking).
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
  const requirementId =
    page.url().match(/\/requirements\/([0-9a-f-]{36})/)?.[1] ?? "";
  await page.getByRole("button", { name: "Add alternative" }).click();
  await page.getByLabel("Alternative name").fill(optionName);
  await page.getByRole("button", { name: "Create alternative" }).click();
  await expect(page.getByRole("link", { name: optionName })).toBeVisible();

  // Log a visit via the supplier-page shortcut (prefills ?supplier=).
  await page.goto(`/projects/${projectId}/suppliers`);
  await page.getByRole("link", { name: supplierName }).click();
  await expect(page.getByRole("heading", { name: supplierName })).toBeVisible();
  await page.getByRole("link", { name: "Log a visit" }).click();
  await expect(page).toHaveURL(
    new RegExp(`/projects/${projectId}/visits/\\?supplier=`),
  );
  await expect(
    page.getByRole("heading", { name: "Store visits" }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // The supplier is prefilled; link requirement + option and add notes.
  await page.getByLabel("Visited on").fill("2026-01-15");
  await page.getByLabel("Internal notes (optional)").fill(visitNote);
  await page.getByLabel("Renovation items").selectOption({ label: reqName });
  await page
    .getByLabel("Alternatives to compare")
    .selectOption({ label: optionName });
  await page.getByRole("button", { name: "Create visit" }).click();
  await expect(page).toHaveURL(
    new RegExp(`/projects/${projectId}/visits/[0-9a-f-]{36}`),
  );
  await expectNoAxeViolations(page);

  // Detail: linked names + notes visible.
  await expect(page.getByText(visitNote)).toBeVisible();
  await expect(
    page.getByRole("link", { name: reqName, exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: optionName })).toBeVisible();
  const captureLink = page.getByRole("link", {
    name: `Capture for ${reqName}`,
  });
  await expect(captureLink).toHaveAttribute(
    "href",
    `/projects/${projectId}/capture/?requirement=${requirementId}&supplier=${supplierId}`,
  );
  await captureLink.click();
  await expect(
    page.getByRole("heading", { name: "Capture an alternative" }),
  ).toBeVisible();
  await expect(page.getByLabel("Requirement (optional)")).toHaveValue(
    requirementId,
  );
  await expect(page.getByLabel("Supplier (optional)")).toHaveValue(supplierId);
  await page.goBack();
  await expect(page.getByText(visitNote)).toBeVisible();
  await expectNoAxeViolations(page);

  // Photo upload on the visit (supplier_visit media target).
  await page
    .getByLabel("File")
    .setInputFiles({ name: "photo.png", mimeType: "image/png", buffer: PNG });
  await page.getByLabel("Label").fill(photoLabel);
  await page.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(page.getByText(photoLabel)).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Download" }).first(),
  ).toBeVisible({ timeout: 15_000 });
  await expectNoAxeViolations(page);

  // Follow-up action: add then complete.
  await page.getByLabel("Description").fill(actionDescription);
  await page.getByLabel("Due on").fill("2026-02-01");
  await page.getByRole("button", { name: "Add action" }).click();
  await expect(page.getByText(actionDescription)).toBeVisible();
  await page.getByRole("button", { name: "Complete action" }).click();
  await expect(page.getByText(/completed/)).toBeVisible();
  await expectNoAxeViolations(page);

  // Archive -> restore round trip on the visit.
  await page.getByRole("button", { name: "Archive visit" }).click();
  const archiveDialog = page.getByRole("dialog");
  await expect(archiveDialog).toBeVisible();
  await archiveDialog.getByRole("button", { name: "Archive visit" }).click();
  await expect(
    page.getByRole("button", { name: "Restore visit" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Restore visit" }).click();
  const restoreDialog = page.getByRole("dialog");
  await expect(restoreDialog).toBeVisible();
  await restoreDialog.getByRole("button", { name: "Restore visit" }).click();
  await expect(
    page.getByRole("button", { name: "Archive visit" }),
  ).toBeVisible();

  // Builder denial in a second context (invite pattern from a-suppliers).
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
  await builderPage.getByLabel("Display name").fill("E2E Visit Builder");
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
    page.getByRole("link", { name: new RegExp(supplierName) }),
  ).toBeVisible();
  await expectNoAxeViolations(page);
  await page
    .getByRole("link", { name: new RegExp(supplierName) })
    .first()
    .click();
  await expect(page.getByText(actionDescription)).toBeVisible();
  await expectNoAxeViolations(page);
});
