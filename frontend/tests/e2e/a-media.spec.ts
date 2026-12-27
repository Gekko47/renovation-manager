import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { addItem, addPhoto } from "./journeys";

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

test("phase 4 journey 3: upload -> processed, room/requirement photos, photos per room", async ({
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
  await roomDialog.getByLabel("Room type").selectOption("kitchen");
  await roomDialog.getByLabel("Name (optional)").fill(roomName);
  await roomDialog.getByRole("button", { name: "Add room" }).click();
  await expect(page.getByRole("heading", { name: roomName })).toBeVisible();
  await page.getByRole("heading", { name: /^Photos of the room itself/ }).click();
  await addPhoto(page, roomPhotoLabel);
  await expectNoAxeViolations(page);

  // An item in the room, with a photo on its page.
  await addItem(page, projectId, reqName);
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

  // Photos lists both under their room (goal P5); papers are kept apart.
  await page.goto(`/projects/${projectId}/files`);
  await expect(page.getByRole("heading", { name: "Photos", exact: true })).toBeVisible();
  const inRoom = page.getByRole("region", { name: `${roomName} 2` });
  await expect(inRoom.getByRole("button")).toHaveCount(2);
  await expect(inRoom.getByRole("button", { name: reqName })).toBeVisible();
  await expect(page.getByRole("heading", { name: /^Without a place/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Show quotes, receipts and other files" }).click();
  await expect(page.getByText("No quotes, receipts or other papers yet.")).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px: Photos remains usable and axe-clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/files`);
  await expect(page.getByRole("heading", { name: "Photos", exact: true })).toBeVisible();
  await expect(inRoom.getByRole("button")).toHaveCount(2);
  await expectNoAxeViolations(page);
});
