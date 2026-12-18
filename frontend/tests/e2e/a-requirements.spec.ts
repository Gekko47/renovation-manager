import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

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

test("phase 3 journey: seeded categories, room, requirement, transition, history, dashboard", async ({
  page,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase3 ${stamp}`;
  const roomName = `E2E Kitchen ${stamp}`;
  const reqName = `E2E Worktop ${stamp}`;

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Categories seeded from Appendix B (visible in settings).
  await page.goto(`/projects/${projectId}/settings`);
  await expect(page.getByText("Flooring")).toBeVisible();
  await expect(page.getByText("External and landscaping")).toBeVisible();
  await expectNoAxeViolations(page);

  // Create a room (rooms-first dialog).
  await page.goto(`/projects/${projectId}/rooms`);
  await expect(page.getByRole("heading", { name: "Rooms" })).toBeVisible();
  await page.getByRole("button", { name: "Create a room" }).click();
  const roomDialog = page.getByRole("dialog");
  await roomDialog.getByLabel("Room name").fill(roomName);
  await roomDialog.getByLabel("Room type").selectOption("kitchen");
  await roomDialog.getByRole("button", { name: "Create room" }).click();
  await expect(page.getByRole("link", { name: roomName })).toBeVisible();
  await expectNoAxeViolations(page);

  // Create a requirement in that room.
  await page.goto(`/projects/${projectId}/requirements`);
  await expect(
    page.getByRole("heading", { name: "Renovation items" }),
  ).toBeVisible();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.locator("#req-room").selectOption({ label: roomName });
  await page.getByLabel("Quantity").fill("2");
  await page.getByRole("button", { name: "Create item" }).click();
  const reqLink = page.getByRole("link", { name: reqName });
  await expect(reqLink).toBeVisible();
  await expectNoAxeViolations(page);

  // Transition to researching with confirmation; history records it.
  await reqLink.click();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  await page.getByLabel("Move to status").selectOption("researching");
  await page.getByLabel("Reason (optional)").fill("starting research");
  await page.getByRole("button", { name: "Change status" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Confirm status change" }).click();
  await expect(page.getByText(/to research → researching/)).toBeVisible();
  await expect(page.getByText(/starting research/)).toBeVisible();
  await expectNoAxeViolations(page);

  // F1 regression: archive -> archived detail stays reachable -> restore.
  await page.getByRole("button", { name: "Archive requirement" }).click();
  const archiveDialog = page.getByRole("dialog");
  await expect(archiveDialog).toBeVisible();
  await archiveDialog
    .getByRole("button", { name: "Archive requirement" })
    .click();
  await expect(
    page.getByRole("button", { name: "Restore requirement" }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  await page.getByRole("button", { name: "Restore requirement" }).click();
  const restoreDialog = page.getByRole("dialog");
  await expect(restoreDialog).toBeVisible();
  await restoreDialog
    .getByRole("button", { name: "Restore requirement" })
    .click();
  await expect(
    page.getByRole("button", { name: "Archive requirement" }),
  ).toBeVisible();

  // F1 regression: room archive -> archived detail reachable -> restore.
  await page.goto(`/projects/${projectId}/rooms`);
  await page.getByRole("link", { name: roomName }).click();
  await expect(page.getByRole("heading", { name: roomName })).toBeVisible();
  await page.getByRole("button", { name: "Archive room" }).click();
  const roomArchiveDialog = page.getByRole("dialog");
  await expect(roomArchiveDialog).toBeVisible();
  await roomArchiveDialog.getByRole("button", { name: "Archive room" }).click();
  await expect(
    page.getByRole("button", { name: "Restore room" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Restore room" }).click();
  const roomRestoreDialog = page.getByRole("dialog");
  await expect(roomRestoreDialog).toBeVisible();
  await roomRestoreDialog.getByRole("button", { name: "Restore room" }).click();
  await expect(
    page.getByRole("button", { name: "Archive room" }),
  ).toBeVisible();

  // Dashboard counts reflect the transition.
  await page.goto(`/projects/${projectId}`);
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByText(/researching/)).toBeVisible();
  await expect(page.getByText(roomName)).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px viewport: requirements list remains usable and axe-clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/requirements`);
  await expect(
    page.getByRole("heading", { name: "Renovation items" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px viewport: requirement detail (and room detail) axe-clean.
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  await expectNoAxeViolations(page);
  await page.goto(`/projects/${projectId}/rooms`);
  await page.getByRole("link", { name: roomName }).click();
  await expect(page.getByRole("heading", { name: roomName })).toBeVisible();
  await expectNoAxeViolations(page);
});
