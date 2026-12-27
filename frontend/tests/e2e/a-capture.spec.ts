import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink, createProject } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

import { inviteBuilder, joinAsBuilder } from "./journeys";

// Journey 7 (plan §13 / §10.3): mobile draft capture, resume, complete, builder
// denial. Filename sorts before auth.spec.ts (which enables MFA) for throttle
// headroom and before the seeded user loses unflagged sign-in.
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";
const FIXTURE_PHOTO = "tests/e2e/fixtures/capture-photo.png";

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

test("phase 13 journey 7: add product -> choose item later; builder denied; axe desktop+390px; 360px no h-overflow", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase13 ${stamp}`;
  const reqName = `E2E Capture Req ${stamp}`;
  const label = `E2E Capture Option ${stamp}`;
  const builderEmail = `capture-builder-${stamp}@example.com`;
  const builderPassword = "builder-password-12345";

  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  const projectId = await createProject(page, projectName, { currency: "EUR" });

  // Requirement to complete the captured option onto.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("1");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  const reqId = page.url().match(/\/requirements\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(reqId).toHaveLength(36);

  // Add a product at 390px without an item, with photo, barcode and notes.
  await page.goto(`/projects/${projectId}/capture`);
  await expect(
    page.getByRole("heading", { name: "Add product" }),
  ).toBeVisible();
  await page.getByLabel("Product name").fill(label);
  await page.getByText("Barcode and notes").click();
  await page
    .getByLabel("Notes (optional)")
    .fill("Captured on the showroom floor");
  await page.getByLabel("Barcode (optional)").fill("5901234123457");
  await page.getByLabel("Choose photo").setInputFiles(FIXTURE_PHOTO);
  await expect(page.getByAltText("Selected photo")).toBeVisible();
  await expectNoAxeViolations(page);
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText(`Saved ${label}.`)).toBeVisible();

  // Choose the item afterwards.
  await page.getByRole("button", { name: `Choose item for ${label}` }).click();
  const finish = page.getByRole("dialog", { name: label });
  await finish.getByRole("button", { name: "For which item?" }).click();
  await page.getByRole("option", { name: reqName }).click();
  await expectNoAxeViolations(page);
  await finish.getByRole("button", { name: "Save", exact: true }).click();
  // The page behind an open sheet is hidden from roles, so wait for it to close.
  await expect(finish).toBeHidden();
  await expect(
    page.getByRole("heading", { name: "Products without an item" }),
  ).toBeHidden();

  // The product is visible on the item.
  await page.goto(`/projects/${projectId}/requirements/${reqId}`);
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  await expect(page.getByRole("link", { name: label })).toBeVisible();
  await expectNoAxeViolations(page);

  // Desktop: axe clean.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(`/projects/${projectId}/capture`);
  await expect(
    page.getByRole("heading", { name: "Add product" }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px: no horizontal overflow.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/capture`);
  await expect(
    page.getByRole("heading", { name: "Add product" }),
  ).toBeVisible();
  const hasHorizontalOverflow = await page.evaluate(
    () =>
      document.documentElement.scrollWidth >
      document.documentElement.clientWidth,
  );
  expect(hasHorizontalOverflow).toBe(false);

  // Builder denial: invite, accept in a second context, no Capture nav / forbidden page.
  await page.setViewportSize({ width: 1280, height: 900 });
  await clickMenuLink(page, "Members");
  const invitePath = await inviteBuilder(page, builderEmail);

  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await joinAsBuilder(builderPage, invitePath, {
    email: builderEmail,
    password: builderPassword,
    name: "E2E Capture Builder",
  });

  const builderNav = builderPage.getByRole("navigation", { name: "Project" });
  await expect(builderNav.getByRole("link", { name: "Product" })).toHaveCount(
    0,
  );
  await expect(
    builderPage
      .getByRole("banner")
      .getByRole("button", { name: "Add", exact: true }),
  ).toHaveCount(0);
  await builderPage.goto(`/projects/${projectId}/capture`);
  await expect(builderPage.getByText("You cannot see this")).toBeVisible();
  await expect(
    builderPage.getByText("Your role cannot add products."),
  ).toBeVisible();
  await builderContext.close();
});
