import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { pick } from "./journeys";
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

test("phase 3 journey: seeded categories, room, requirement, transition, history, dashboard", async ({
  page,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase3 ${stamp}`;
  const roomName = `E2E Kitchen ${stamp}`;
  const reqName = "Worktop";

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  const projectId = await createProject(page, projectName);

  // Categories seeded from Appendix B (visible in settings).
  await page.goto(`/projects/${projectId}/settings`);
  await page.getByRole("heading", { name: "Types" }).click();
  await expect(page.getByText("Flooring", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Worktop", { exact: true }).first()).toBeVisible();
  await expectNoAxeViolations(page);

  // Create a room (rooms-first dialog).
  await page.goto(`/projects/${projectId}/rooms`);
  await expect(page.getByRole("heading", { name: "Rooms" })).toBeVisible();
  await page.getByRole("button", { name: "Add room" }).click();
  const roomDialog = page.getByRole("dialog");
  await roomDialog.getByLabel("Room type").selectOption("kitchen");
  await roomDialog.getByLabel("Name (optional)").fill(roomName);
  await roomDialog.getByRole("button", { name: "Add room" }).click();
  await expect(page.getByRole("heading", { name: roomName })).toBeVisible();
  await expectNoAxeViolations(page);

  // Plan something for that room: only a room and a type are asked (goal A2).
  await page.goto(`/projects/${projectId}/requirements`);
  await expect(page.getByRole("heading", { name: "All items" })).toBeVisible();
  await page.getByRole("banner").getByRole("button", { name: "Add", exact: true }).click();
  const add = page.getByRole("dialog", { name: "Add", exact: true });
  await expect(add.getByRole("button", { name: "Room", exact: true })).toContainText(roomName);
  await pick(add, "Type", reqName);
  await expectNoAxeViolations(page);
  await add.getByRole("button", { name: `Save to ${roomName}, ${reqName}` }).click();
  await expect(add).toBeHidden();
  await page.goto(`/projects/${projectId}/requirements`);
  const reqLink = page.getByRole("link", { name: reqName });
  await expect(reqLink).toBeVisible();
  await expectNoAxeViolations(page);

  // Transition to researching with confirmation; history records it.
  await reqLink.click();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  await page.getByRole("button", { name: "Item options" }).click();
  await page.getByRole("menuitem", { name: "Change status" }).click();
  const dialog = page.getByRole("dialog", { name: "Change status" });
  await dialog.getByLabel("Move to status").selectOption("researching");
  await dialog.getByLabel("Reason (optional)").fill("starting research");
  await expectNoAxeViolations(page);
  await dialog.getByRole("button", { name: "Save status" }).click();
  await expect(dialog).toBeHidden();
  await page.getByText("History", { exact: true }).click();
  await expect(page.getByText(/To research → Researching/)).toBeVisible();
  await expect(page.getByText(/starting research/)).toBeVisible();
  await expectNoAxeViolations(page);

  // F1 regression: archive -> archived detail stays reachable -> restore.
  await page.getByRole("button", { name: "Item options" }).click();
  await page.getByRole("menuitem", { name: "Archive item" }).click();
  const archiveDialog = page.getByRole("dialog");
  await expect(archiveDialog).toBeVisible();
  await archiveDialog.getByRole("button", { name: "Archive item" }).click();
  await expect(
    page.getByRole("button", { name: "Restore item" }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  await page.getByRole("button", { name: "Restore item" }).click();
  await expect(
    page.getByRole("button", { name: "Item options" }),
  ).toBeVisible();

  // F1 regression: room archive -> archived detail reachable -> restore.
  await page.goto(`/projects/${projectId}/rooms`);
  await expect(page.getByRole("heading", { name: roomName })).toBeVisible();
  await page.getByRole("button", { name: "Room options" }).click();
  await page.getByRole("menuitem", { name: "Archive room" }).click();
  const roomArchiveDialog = page.getByRole("dialog");
  await expect(roomArchiveDialog).toBeVisible();
  await roomArchiveDialog.getByRole("button", { name: "Archive room" }).click();
  await expect(
    page.getByRole("button", { name: "Restore room" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Restore room" }).click();
  await expect(
    page.getByRole("button", { name: "Room options" }),
  ).toBeVisible();

  // The overview names the project and shows progress per room.
  await page.goto(`/projects/${projectId}`);
  await expect(page.getByRole("heading", { name: projectName })).toBeVisible();
  await expect(page.getByText("0 of 1").first()).toBeVisible();
  await expect(page.getByRole("link", { name: roomName })).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px viewport: requirements list remains usable and axe-clean.
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`/projects/${projectId}/requirements`);
  await expect(
    page.getByRole("heading", { name: "All items" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await expectNoAxeViolations(page);

  // 360px viewport: requirement detail (and room detail) axe-clean.
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  await expectNoAxeViolations(page);
  await page.goto(`/projects/${projectId}/rooms`);
  await expect(page.getByRole("heading", { name: roomName })).toBeVisible();
  await expectNoAxeViolations(page);
});
