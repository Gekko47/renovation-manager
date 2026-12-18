import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const CHANGE_EMAIL = process.env.E2E_CHANGE_EMAIL ?? "change@example.com";
const CHANGE_PASSWORD =
  process.env.E2E_CHANGE_PASSWORD ?? "change-password-12345";
const NEW_PASSWORD = "Quiet-Harbour-Granite-7821";

test("phase 3b: bootstrap admin is forced to change password before using the app", async ({
  page,
}) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(CHANGE_EMAIL);
  await page.getByLabel("Password").fill(CHANGE_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/change-password/);
  await expect(
    page.getByRole("heading", { name: "Change your password" }),
  ).toBeVisible();
  await expect(
    page.getByText(/restricted until you choose a new password/i),
  ).toBeVisible();

  // While restricted every other API route returns 403 password_change_required.
  const blocked = await page.evaluate(async () => {
    const response = await fetch("/api/v1/projects/", {
      credentials: "include",
    });
    return { status: response.status, body: await response.json() };
  });
  expect(blocked.status).toBe(403);
  expect(blocked.body.error.code).toBe("password_change_required");

  // Direct navigation to the app shell redirects back to /change-password.
  await page.goto("/projects");
  await expect(page).toHaveURL(/\/change-password/);

  const axe = await new AxeBuilder({ page }).analyze();
  expect(axe.violations).toEqual([]);

  await page.setViewportSize({ width: 360, height: 720 });
  const overflow = await page.evaluate(
    () =>
      document.documentElement.scrollWidth >
      document.documentElement.clientWidth,
  );
  expect(overflow).toBe(false);

  await page
    .getByLabel("Current password", { exact: true })
    .fill(CHANGE_PASSWORD);
  await page.getByLabel("New password", { exact: true }).fill(NEW_PASSWORD);
  await page
    .getByLabel("Confirm new password", { exact: true })
    .fill(NEW_PASSWORD);
  await page.getByRole("button", { name: "Change password" }).click();

  await expect(page).toHaveURL(/\/projects/);
  await expect(
    page.getByRole("heading", { name: "Your projects" }),
  ).toBeVisible();

  // The change lifts the restriction and persists across reload.
  await page.reload();
  await expect(page).toHaveURL(/\/projects/);
  const allowed = await page.evaluate(async () => {
    const response = await fetch("/api/v1/projects/", {
      credentials: "include",
    });
    return response.status;
  });
  expect(allowed).toBe(200);
});
