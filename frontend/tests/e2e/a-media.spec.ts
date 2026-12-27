import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { addPhoto } from "./journeys";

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

test("phase 4 journey 3: upload -> processed, room/requirement photos, files library", async ({
  page,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase4 ${stamp}`;
  const roomName = `E2E Media Room ${stamp}`;
  const reqName = `E2E Media Req ${stamp}`;
  const roomPhotoLabel = `Room photo ${stamp}`;
  const reqPhotoLabel = `Requirement photo ${stamp}`;

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  const projectId = await createProject(page, projectName);

  // Create a room (rooms-first dialog), then upload a photo on the room page.
  await page.goto(`/projects/${projectId}/rooms`);
  await page.getByRole("button", { name: "Add room" }).click();
  const roomDialog = page.getByRole("dialog");
  await roomDialog.getByLabel("Room name").fill(roomName);
  await roomDialog.getByLabel("Room type").selectOption("kitchen");
  await roomDialog.getByRole("button", { name: "Create room" }).click();
  await expect(page.getByRole("heading", { name: roomName })).toBeVisible();
  await page.getByText("Photos and files").click();
  await addPhoto(page, roomPhotoLabel);
  await expectNoAxeViolations(page);

  // Create a requirement in the room, upload a photo on its page.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.locator("#req-room").selectOption({ label: roomName });
  await page.getByLabel("Quantity").fill("1");
  await page.getByRole("button", { name: "Create item" }).click();
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  await page.getByText("Photos and files").click();
  await addPhoto(page, reqPhotoLabel);
  // The original is one tap away in the photo's own sheet.
  await page.getByRole("button", { name: reqPhotoLabel }).click();
  const photo = page.getByRole("dialog", { name: reqPhotoLabel });
  const href = await photo
    .getByRole("link", { name: "Download" })
    .getAttribute("href");
  expect((await page.request.get(href ?? "")).status()).toBe(200);
  await photo.getByRole("button", { name: "Close" }).click();
  await expect(photo).toBeHidden();
  await expectNoAxeViolations(page);

  // Files library lists both processed uploads.
  await page.goto(`/projects/${projectId}/files`);
  await expect(page.getByRole("heading", { name: "Files" })).toBeVisible();
  await expect(page.getByText(roomPhotoLabel)).toBeVisible();
  await expect(page.getByText(reqPhotoLabel)).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px: files library remains usable and axe-clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/files`);
  await expect(page.getByRole("heading", { name: "Files" })).toBeVisible();
  await expect(page.getByText(roomPhotoLabel)).toBeVisible();
  await expectNoAxeViolations(page);
});
