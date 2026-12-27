import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { addItem, addStore, pick } from "./journeys";
import { createProject } from "./navigation";

const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";
/** Drawn by a computer: proves the route works, not how well it reads photos. */
const PRICE_TAG = "tests/e2e/fixtures/price-tag.jpg";

test("details read from a photo fill in the form and are saved only by the user", async ({
  page,
}) => {
  const stamp = Date.now();
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects/);
  const me = await (await page.request.get("/api/v1/auth/me/")).json();
  test.skip(!me.features.ocr_import, "Reading text from photos is off here.");
  const projectId = await createProject(page, `E2E Read ${stamp}`, {
    currency: "GBP",
  });
  const count = async (list: string) =>
    (
      await (
        await page.request.get(`/api/v1/projects/${projectId}/${list}/`)
      ).json()
    ).count;

  await addStore(page, projectId, "Tile Depot");
  await addItem(page, projectId, "Wall tiles");
  await page.goto(`/projects/${projectId}/capture`);
  await page.getByLabel("Choose photos").setInputFiles(PRICE_TAG);
  await pick(page, "Room", "Kitchen");
  await pick(page, "Type", "Flooring");
  await page.getByRole("button", { name: "Read text from photo" }).click();
  await expect(
    page.getByRole("button", { name: "Use this for Price" }),
  ).toBeVisible({ timeout: 90_000 });
  await expect(page.getByLabel("Name (optional)", { exact: true })).toHaveValue("");
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(
      () =>
        document.documentElement.scrollWidth <=
        document.documentElement.clientWidth,
    ),
  ).toBe(true);
  // Nothing was saved and the copy that was read is gone.
  await expect.poll(() => count("assets")).toBe(0);
  expect(await count("options")).toBe(0);

  await page.getByRole("button", { name: "Use all" }).click();
  await expect(page.getByLabel("Name (optional)", { exact: true })).toHaveValue(
    "Metro White Gloss Tile",
  );
  await expect(page.getByLabel("Price (optional)")).toHaveValue("24.95");
  await expect(page.getByLabel("Currency")).toHaveValue("EUR");
  await page.getByLabel("Name (optional)", { exact: true }).fill(`Metro tile ${stamp}`);
  await pick(page, "Store (optional)", "Tile Depot");
  await page.getByRole("button", { name: "Save to Kitchen, Wall tiles" }).click();
  await expect(page.getByText(`Metro tile ${stamp} saved in Kitchen.`)).toBeVisible();
  expect(await count("assets")).toBe(1);
});
