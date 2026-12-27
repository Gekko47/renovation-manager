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
  const types = (await (await page.request.get(`${api}/categories/`)).json()).results as {
    id: string;
    kind: string;
  }[];
  const room = await create("rooms", { name: "Kitchen" });
  const items: Record<string, string> = {};
  for (const [name, kind] of [
    ["Wall tiles", "tiles"],
    ["Floor", "flooring"],
  ])
    items[name] = (
      await create("requirements", {
        name,
        room: room.id,
        category: types.find((type) => type.kind === kind)?.id,
        quantity: "1",
      })
    ).id;
  await addStore(page, projectId, "Tile Depot");

  // Another room, whose items must not be suggested for photos taken for the kitchen.
  const bathroom = await create("rooms", { name: "Bathroom", room_type: "bathroom" });
  await create("requirements", {
    name: "Bathroom wall tiles",
    room: bathroom.id,
    category: types.find((type) => type.kind === "tiles")?.id,
    quantity: "1",
  });

  // Goal A7: several photos of different things, and the room comes first.
  await page.goto(`/projects/${projectId}/rooms/${room.id}`);
  await page.getByRole("button", { name: "Add to Kitchen" }).click();
  const add = page.getByRole("dialog", { name: "Add", exact: true });
  await add.getByLabel("Choose photos").setInputFiles([ONE_PRODUCT, TWO_PRODUCTS]);
  await add.getByRole("radio", { name: "Different products" }).check({ force: true });
  await expect(add.getByRole("button", { name: "Type", exact: true })).toHaveCount(0);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await add.getByRole("button", { name: "Save 2 photos to Kitchen" }).click();
  await expect(add).toBeHidden();
  await page.goto(`/projects/${projectId}/files`);
  await expect(page.getByText("New for Wall tiles, Kitchen")).toBeVisible({
    timeout: 120_000,
  });
  await expect(page.getByText(/One of 2 things in this photo/)).toHaveCount(2, {
    timeout: 120_000,
  });
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  expect(
    await page.evaluate(
      () =>
        document.documentElement.scrollWidth <= document.documentElement.clientWidth,
    ),
  ).toBe(true);
  await expect(page.getByText(/Bathroom wall tiles/)).toHaveCount(0);
  // Only suggestions so far.
  expect(await options()).toEqual([]);

  await page.getByRole("button", { name: "Save 1 alternative" }).click();
  await expect(page.getByText("Saved 1 alternative.")).toBeVisible();
  await expect(page.getByText("New for Wall tiles, Kitchen")).toHaveCount(0);

  await page.getByRole("button", { name: "Choose Harbour Oak Floor" }).click();
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByLabel("Price (optional)")).toHaveValue("23.99");
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await sheet.getByRole("button", { name: "Save", exact: true }).click();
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
