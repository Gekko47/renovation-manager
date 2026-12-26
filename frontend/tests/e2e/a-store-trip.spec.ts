import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { createProject } from "./navigation";

// Journey 8 (completion plan R4): a phone in a store with poor signal.
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";
const FIXTURE_PHOTO = "tests/e2e/fixtures/capture-photo.png";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects/);
}

async function expectClean(page: Page) {
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
  const overflow = await page.evaluate(
    () =>
      document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  expect(overflow).toBe(false);
}

async function create(page: Page, path: string, body: Record<string, unknown>) {
  const token = (await page.context().cookies()).find(({ name }) => name === "csrftoken");
  const response = await page.request.post(`/api/v1/projects/${path}/`, {
    data: body,
    headers: { "X-CSRFToken": token?.value ?? "", Referer: page.url() },
  });
  expect(response.ok(), await response.text()).toBe(true);
  return (await response.json()) as { id: string };
}

async function list<T>(page: Page, path: string): Promise<T[]> {
  const response = await page.request.get(`/api/v1/projects/${path}`);
  expect(response.ok()).toBe(true);
  return ((await response.json()) as { results: T[] }).results;
}

test("journey 8: known store in six taps, offline save survives reload and uploads once", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const stamp = Date.now();
  const store = `E2E Trip Store ${stamp}`;
  const tiles = `E2E Trip Tiles ${stamp}`;
  await signIn(page);
  const pid = await createProject(page, `E2E Trip ${stamp}`);
  const supplier = await create(page, `${pid}/suppliers`, {
    name: store,
    supplier_type: "retailer",
  });
  const room = await create(page, `${pid}/rooms`, { name: "Bathroom", room_type: "bathroom" });
  const [category] = await list<{ id: string }>(page, `${pid}/categories/`);
  const item = await create(page, `${pid}/requirements`, {
    name: tiles,
    category: category.id,
    room: room.id,
    quantity: "1",
    unit: "each",
  });

  // Logging a product at a known store: six taps from any project screen, photo included.
  let taps = 0;
  const tap = async (target: ReturnType<Page["getByRole"]>) => {
    taps += 1;
    await target.tap();
  };
  const tabs = page.getByRole("navigation", { name: "Bottom navigation" });
  await tap(tabs.getByRole("link", { name: "Stores" }));
  await tap(page.getByRole("button", { name: `I’m here: ${store}` }));
  await expect(page.getByText("What are you looking for")).toBeVisible();
  await expectClean(page);
  await tap(page.getByRole("dialog").getByText(tiles, { exact: true }));
  await tap(page.getByRole("button", { name: "Start visit" }));
  // The product form is open and the only item is chosen.
  const sheet = page.getByRole("dialog", { name: "Add product" });
  await expect(sheet.getByRole("radio", { name: tiles })).toBeChecked();
  const camera = page.waitForEvent("filechooser");
  await tap(sheet.getByText("Take photo"));
  await (await camera).setFiles(FIXTURE_PHOTO);
  await expect(sheet.getByAltText("Selected photo")).toBeVisible();
  await sheet.getByLabel("Product name").fill("Blue tile");
  await sheet.getByLabel("Price (optional)").fill("24.90");
  await expectClean(page);
  await tap(sheet.getByRole("button", { name: "Save", exact: true }));
  await expect(page.getByRole("link", { name: "Blue tile" })).toBeVisible();
  expect(taps).toBeLessThanOrEqual(6);

  // The signal drops after the server stored the product but before it answered.
  let lostAnswers = 0;
  await page.route("**/api/v1/projects/*/options/", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    lostAnswers += 1;
    await route.fetch();
    await route.abort("connectionfailed");
  });
  await page.getByRole("button", { name: "Add product", exact: true }).tap();
  await sheet.getByLabel("Product name").fill("Green tile");
  await sheet.getByLabel("Price (optional)").fill("19.50");
  await sheet.getByLabel("Choose photo").setInputFiles(FIXTURE_PHOTO);
  await expect(sheet.getByAltText("Selected photo")).toBeVisible();
  await sheet.getByRole("button", { name: "Save and add another" }).tap();
  await expect(
    sheet.getByText("Green tile is saved on this device. Uploading when connection returns."),
  ).toBeVisible();
  // Ready for the next product straight away, for the same item.
  await expect(sheet.getByLabel("Product name")).toHaveValue("");
  await expect(sheet.getByRole("radio", { name: tiles })).toBeChecked();
  await sheet.getByRole("button", { name: "Close" }).tap();
  await expect(page.getByText("1 product waiting to upload")).toBeVisible();
  await expectClean(page);

  // It survives a reload, and nothing was cached by a service worker.
  await page.reload();
  await expect(page.getByText("1 product waiting to upload")).toBeVisible();
  expect(
    await page.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).length),
  ).toBe(0);

  // Signing out would lose it, so that needs a confirmation.
  await page.getByRole("button", { name: "Account menu" }).tap();
  await page.getByRole("menuitem", { name: "Sign out" }).tap();
  await expect(page.getByText(/Signing out deletes it from this device/)).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).tap();

  // Signal returns: one more product and photo, one price, on the item and the visit.
  await page.unroute("**/api/v1/projects/*/options/");
  await page.getByRole("button", { name: "Retry Green tile" }).tap();
  await expect(page.getByText("1 product waiting to upload")).toBeHidden({ timeout: 20_000 });
  await expect(page.getByRole("link", { name: "Green tile" })).toBeVisible();
  expect(lostAnswers).toBeGreaterThan(0);
  const products = await list<{ id: string; name: string; requirement: string }>(
    page,
    `${pid}/options/`,
  );
  const green = products.filter(({ name }) => name === "Green tile");
  expect(green).toHaveLength(1);
  expect(green[0].requirement).toBe(item.id);
  expect(await list(page, `${pid}/assets/`)).toHaveLength(2);
  const offers = await list<{ id: string; supplier: string }>(
    page,
    `${pid}/options/${green[0].id}/offers/`,
  );
  expect(offers.map((offer) => offer.supplier)).toEqual([supplier.id]);
  expect(
    await list(page, `${pid}/options/${green[0].id}/offers/${offers[0].id}/prices/`),
  ).toHaveLength(1);

  // Discard, and sign-out with a clean device.
  await page.route("**/api/v1/projects/*/options/", (route) =>
    route.request().method() === "POST" ? route.abort() : route.continue(),
  );
  await page.getByRole("button", { name: "Add product", exact: true }).tap();
  await sheet.getByLabel("Product name").fill("Never mind");
  await sheet.getByRole("button", { name: "Save", exact: true }).tap();
  await page.getByRole("button", { name: "Discard Never mind" }).tap();
  await page.getByRole("button", { name: "Discard", exact: true }).tap();
  await expect(page.getByText("1 product waiting to upload")).toBeHidden();
  await page.getByRole("button", { name: "Account menu" }).tap();
  await page.getByRole("menuitem", { name: "Sign out" }).tap();
  await expect(page).toHaveURL(/\/login/);
});
