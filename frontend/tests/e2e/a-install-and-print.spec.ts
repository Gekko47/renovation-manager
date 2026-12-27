import { expect, test } from "@playwright/test";

import { createProject } from "./navigation";

const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";

test("the app can be put on a home screen", async ({ page }) => {
  await page.goto("/login");
  const link = page.locator('link[rel="manifest"]');
  const path = (await link.getAttribute("href")) ?? "";
  const answer = await page.request.get(path);
  expect(answer.status()).toBe(200);
  expect(answer.headers()["content-type"]).toContain("application/manifest+json");
  const manifest = await answer.json();
  expect(manifest).toMatchObject({ start_url: "/", display: "standalone" });
  const touchIcon = await page
    .locator('link[rel="apple-touch-icon"]')
    .getAttribute("href");
  for (const src of [
    ...manifest.icons.map((icon: { src: string }) => icon.src),
    touchIcon,
  ]) {
    const icon = await page.request.get(src);
    expect(icon.status(), src).toBe(200);
    expect(icon.headers()["content-type"], src).toBe("image/png");
  }
  // Everyone who uses the app can get its source (AGPL).
  await expect(page.getByRole("link", { name: "Source code" })).toHaveAttribute(
    "href",
    /^https:\/\//,
  );
});

test("a printed page has the content without menus and buttons", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects/);
  const id = await createProject(page, `E2E Print ${Date.now()}`);
  await page.goto(`/projects/${id}/requirements`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("banner").first()).toBeVisible();
  await page.emulateMedia({ media: "print" });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("button")).toHaveCount(0);
  await expect(page.getByRole("complementary", { name: "Side menu" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Open menu" })).toHaveCount(0);
});
