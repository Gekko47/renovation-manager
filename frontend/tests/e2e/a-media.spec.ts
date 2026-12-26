import AxeBuilder from "@axe-core/playwright";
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

async function uploadPhoto(page: Page, label: string) {
  await page
    .getByLabel("File")
    .setInputFiles({ name: "photo.png", mimeType: "image/png", buffer: PNG });
  await page.getByLabel("Label").fill(label);
  await page.getByRole("button", { name: "Upload", exact: true }).click();
  // Processed (ready) assets show a Download link; pending shows Processing…
  await expect(page.getByText(label)).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Download" }).first(),
  ).toBeVisible({ timeout: 15_000 });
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
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Create a room (rooms-first dialog), then upload a photo on the room page.
  await page.goto(`/projects/${projectId}/rooms`);
  await page.getByRole("button", { name: "Add room" }).click();
  const roomDialog = page.getByRole("dialog");
  await roomDialog.getByLabel("Room name").fill(roomName);
  await roomDialog.getByLabel("Room type").selectOption("kitchen");
  await roomDialog.getByRole("button", { name: "Create room" }).click();
  await expect(page.getByRole("heading", { name: roomName })).toBeVisible();
  await page.getByText("Photos and files").click();
  await uploadPhoto(page, roomPhotoLabel);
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
  await uploadPhoto(page, reqPhotoLabel);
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
