import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink, createProject } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

import { addItem, inviteBuilder, joinAsBuilder, pick } from "./journeys";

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

test("phase 13 journey 7: a photo without a place is counted, found and placed; builder denied; axe desktop+390px; 360px no h-overflow", async ({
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

  await addItem(page, projectId, reqName);

  // Goal P3: a room and a type are needed. Without a photo there is no way round it.
  await page.goto(`/projects/${projectId}/capture`);
  await expect(page.getByRole("heading", { name: "Add", exact: true })).toBeVisible();
  await pick(page, "Room", "Kitchen");
  await expect(page.getByRole("listbox")).toBeVisible();
  await page.keyboard.press("Escape");
  const save = page.getByRole("main").getByRole("button", { name: /^Save/ });
  await expect(save).toBeDisabled();
  await expect(page.getByLabel("Name (optional)", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Choose the place later" })).toHaveCount(0);

  // With a photo it can wait, and the app says where it waits (goal P4).
  await page.getByLabel("Choose photos").setInputFiles(FIXTURE_PHOTO);
  await expect(page.getByAltText("Photo 1")).toBeVisible();
  await expect(save).toBeDisabled();
  await expectNoAxeViolations(page);
  await page.getByRole("button", { name: "Choose the place later" }).click();
  await expect(
    page.getByText("Photo saved under Photos, without a place."),
  ).toBeVisible();
  const photosTab = page
    .getByRole("navigation", { name: "Bottom navigation" })
    .getByRole("link", { name: /Photos$/ });
  await expect(photosTab).toContainText("1");
  await page.goto(`/projects/${projectId}/rooms`);
  await page.getByRole("link", { name: "1 photo without a place" }).click();
  await expect(page.getByRole("heading", { name: "Without a place 1" })).toBeVisible();
  await expectNoAxeViolations(page);

  // Give it its place, with a name, a barcode and notes.
  const choose = page.getByRole("button", { name: "Choose a place for photo 1" });
  await expect(choose).toBeEnabled({ timeout: 30_000 });
  await choose.click();
  const place = page.getByRole("dialog", { name: "Choose a place" });
  await expect(place.getByRole("button", { name: "Room", exact: true })).toContainText("Kitchen");
  await pick(place, "Type", "Flooring");
  await place.getByLabel("Name (optional)", { exact: true }).fill(label);
  await place.getByText("Barcode, currency and notes").click();
  await place.getByLabel("Notes (optional)").fill("Captured on the showroom floor");
  await place.getByLabel("Barcode (optional)").fill("5901234123457");
  await expectNoAxeViolations(page);
  await place.getByRole("button", { name: `Save to Kitchen, ${reqName}` }).click();
  await expect(place).toBeHidden();
  await expect(page.getByRole("heading", { name: /^Without a place/ })).toHaveCount(0);
  await expect(photosTab).not.toContainText("1");
  await expect(
    page.getByRole("region", { name: /^Kitchen/ }).getByRole("button", { name: label }),
  ).toBeVisible();

  // The alternative is on the item, with its photo.
  await page.goto(`/projects/${projectId}/rooms`);
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByRole("link", { name: label })).toBeVisible();
  await expectNoAxeViolations(page);

  // Desktop: axe clean.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(`/projects/${projectId}/capture`);
  await expect(
    page.getByRole("heading", { name: "Add", exact: true }),
  ).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px: no horizontal overflow.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/capture`);
  await expect(
    page.getByRole("heading", { name: "Add", exact: true }),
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
  await expect(builderNav.getByRole("link", { name: "Stores" })).toHaveCount(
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
    builderPage.getByText("Your role cannot add anything."),
  ).toBeVisible();
  await builderContext.close();
});
