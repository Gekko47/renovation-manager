import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { addStore } from "./journeys";
import { createProject } from "./navigation";

const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";
/** Drawn by a computer: proves the route works, not how well it reads photos. */
const ONE_PRODUCT = "tests/e2e/fixtures/price-tag.jpg";
const TWO_PRODUCTS = "tests/e2e/fixtures/two-products.jpg";

test("photos of several products are sorted, and saved only when confirmed", async ({
  page,
}) => {
  test.setTimeout(240_000);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects/);
  const me = await (await page.request.get("/api/v1/auth/me/")).json();
  test.skip(!me.features.ocr_import, "Reading text from photos is off here.");
  const projectId = await createProject(page, `E2E Sort ${Date.now()}`, {
    currency: "EUR",
  });
  const api = `/api/v1/projects/${projectId}`;
  const token = (await page.context().cookies()).find(({ name }) =>
    name.includes("csrftoken"),
  )?.value;
  const create = async (list: string, data: object) => {
    const answer = await page.request.post(`${api}/${list}/`, {
      data,
      headers: { "X-CSRFToken": token ?? "", Referer: page.url() },
    });
    expect(answer.status(), await answer.text()).toBe(201);
    return answer.json();
  };
  const options = async () =>
    (await (await page.request.get(`${api}/options/`)).json()).results as {
      name: string;
      requirement: string | null;
    }[];
  const category = (await (await page.request.get(`${api}/categories/`)).json())
    .results[0];
  const room = await create("rooms", { name: "Kitchen" });
  const items: Record<string, string> = {};
  for (const name of ["Wall tiles", "Floor"])
    items[name] = (
      await create("requirements", {
        name,
        room: room.id,
        category: category.id,
        quantity: "1",
      })
    ).id;
  await addStore(page, projectId, "Tile Depot");

  await page.goto(`/projects/${projectId}/capture?photos=1`);
  await page.getByLabel("Store (optional)").click();
  await page.getByRole("option", { name: "Tile Depot" }).click();
  await page.getByLabel("Choose photos").setInputFiles([ONE_PRODUCT, TWO_PRODUCTS]);
  await expect(page.getByText("New in Wall tiles, Kitchen")).toBeVisible({
    timeout: 120_000,
  });
  await expect(page.getByText(/One of 2 products in this photo/)).toHaveCount(2, {
    timeout: 120_000,
  });
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(
      () =>
        document.documentElement.scrollWidth <= document.documentElement.clientWidth,
    ),
  ).toBe(true);
  // Only suggestions so far.
  expect(await options()).toEqual([]);

  await page.getByRole("button", { name: "Save 1 product" }).click();
  await expect(page.getByText("Saved 1 product.")).toBeVisible();
  await expect(page.getByText("New in Wall tiles, Kitchen")).toHaveCount(0);

  await page.getByRole("button", { name: "Choose Harbour Oak Floor" }).click();
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByLabel("Price (optional)")).toHaveValue("23.99");
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await sheet.getByRole("button", { name: "Save product" }).click();
  await expect(page.getByText("Saved Harbour Oak Floor.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Choose Dune Ash Floor" })).toBeVisible();

  const saved = Object.fromEntries(
    (await options()).map(({ name, requirement }) => [name, requirement]),
  );
  expect(saved).toEqual({
    "Metro White Gloss Tile": items["Wall tiles"],
    "Harbour Oak Floor": items["Floor"],
  });
});
