import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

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

test("phase 13 journey 7: capture draft -> resume -> complete; builder denied; axe desktop+390px; 360px no h-overflow", async ({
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
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByLabel("Currency (optional)").fill("EUR");
  await page.getByRole("button", { name: "Create project" }).click();
  // U2 default landing: phone internal members land on Stores (`/visits`).
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/visits\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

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

  // Capture at 390px: photo + label + notes + manual barcode -> draft.
  await page.goto(`/projects/${projectId}/capture`);
  await expect(
    page.getByRole("heading", { name: "Capture an alternative" }),
  ).toBeVisible();
  await page.getByLabel("Label").fill(label);
  await page
    .getByLabel("Notes (optional)")
    .fill("Captured on the showroom floor");
  await page.getByLabel("Barcode (optional)").fill("5901234123457");
  await page
    .getByLabel("Photo (JPEG, PNG or WebP)")
    .setInputFiles(FIXTURE_PHOTO);
  await expect(page.getByText(/Selected: capture-photo\.png/)).toBeVisible();
  await expectNoAxeViolations(page);
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Draft saved.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Resume" })).toBeVisible();
  await expect(page.getByText(label)).toBeVisible();

  // Resume, assign the requirement and complete.
  await page.getByRole("button", { name: "Resume" }).click();
  await expect(page.getByLabel("Label")).toHaveValue(label);
  await page
    .getByLabel("Requirement (optional)")
    .selectOption({ label: reqName });
  await page.getByRole("button", { name: "Save and complete" }).click();
  await expect(page.getByText("Saved and completed.")).toBeVisible();

  // The completed option is visible on the requirement.
  await page.goto(`/projects/${projectId}/requirements/${reqId}`);
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  await expect(page.getByRole("link", { name: label })).toBeVisible();
  await expectNoAxeViolations(page);

  // Desktop capture: axe clean.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(`/projects/${projectId}/capture`);
  await expect(
    page.getByRole("heading", { name: "Capture an alternative" }),
  ).toBeVisible();
  await expect(page.getByText("No drafts yet.")).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px: no horizontal overflow.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/capture`);
  await expect(
    page.getByRole("heading", { name: "Capture an alternative" }),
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
  await builderPage.getByLabel("Display name").fill("E2E Capture Builder");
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

  const builderNav = builderPage.getByRole("navigation", { name: "Project" });
  await expect(
    builderNav.getByRole("link", { name: "Capture a product" }),
  ).toHaveCount(0);
  await expect(
    builderPage
      .getByRole("banner")
      .getByRole("button", { name: "Add", exact: true }),
  ).toHaveCount(0);
  await builderPage.goto(`/projects/${projectId}/capture`);
  await expect(builderPage.getByText(/403 — Access denied/)).toBeVisible();
  await expect(
    builderPage.getByText("Capturing products requires catalog write access."),
  ).toBeVisible();
  await builderContext.close();
});
