import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// The main screen (completion plan R2): pick a room, see everything planned in it.
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";
const BUILDER_PASSWORD = "Builder-password-12345";

async function signIn(page: Page, email = EMAIL, password = PASSWORD) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

async function expectUsable(page: Page, where: string) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations, where).toEqual([]);
  const overflow = await page.evaluate(
    () =>
      document.documentElement.scrollWidth -
      document.documentElement.clientWidth,
  );
  expect(overflow, `${where}: sideways scroll`).toBeLessThanOrEqual(0);
}

async function send<T>(
  page: Page,
  method: "GET" | "POST",
  path: string,
  data?: unknown,
): Promise<T> {
  const csrf = (await page.context().cookies()).find(
    (cookie) => cookie.name === "csrftoken",
  )?.value;
  const response = await page.request.fetch(path, {
    method,
    data,
    headers: { "X-CSRFToken": csrf ?? "", Referer: page.url() },
  });
  expect(response.ok(), `${method} ${path}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

for (const viewport of [
  { width: 390, height: 844 },
  { width: 1440, height: 900 },
]) {
  test(`rooms: choose a room, plan it and reach the store at ${viewport.width}px`, async ({
    browser,
  }) => {
    const context = await browser.newContext({ viewport });
    const page = await context.newPage();
    const stamp = `${viewport.width}-${Date.now()}`;
    await page.goto("/login");
    await signIn(page);
    await expect(page).toHaveURL(/\/projects/);
    const project = await send<{ id: string }>(page, "POST", "/api/v1/projects/", {
      name: `E2E Rooms ${stamp}`,
    });
    const api = `/api/v1/projects/${project.id}`;
    const base = `/projects/${project.id}`;

    // A new project starts from room chips.
    await page.goto(`${base}/rooms`);
    await expect(
      page.getByRole("heading", { name: "Rooms", exact: true }),
    ).toBeVisible();
    await page.getByRole("checkbox", { name: "Kitchen" }).check({ force: true });
    await page.getByRole("checkbox", { name: "Bathroom" }).check({ force: true });
    await expectUsable(page, "room chips");
    await page.getByRole("button", { name: "Add 2 rooms" }).click();
    await expect(
      page.getByRole("heading", { name: "Bathroom", level: 1 }),
    ).toBeVisible();
    await page
      .getByRole("navigation", { name: "Choose a room" })
      .getByRole("link", { name: "Kitchen" })
      .click();
    await expect(
      page.getByRole("heading", { name: "Kitchen", level: 1 }),
    ).toBeVisible();
    await expectUsable(page, "empty room");

    // One sheet from the Add button, the room and the item (goals A1 and A4).
    const sheet = page.getByRole("dialog", { name: "Add", exact: true });
    const inBar = page
      .getByRole(viewport.width < 768 ? "navigation" : "banner", {
        name: viewport.width < 768 ? "Bottom navigation" : undefined,
      })
      .getByRole("button", { name: "Add", exact: true });
    await inBar.click();
    await expect(sheet.getByRole("button", { name: "Room", exact: true })).toContainText("Kitchen");
    await page.keyboard.press("Escape");
    await expect(sheet).toBeHidden();
    await page.getByRole("button", { name: "Add to Kitchen" }).click();
    await expect(sheet.getByRole("button", { name: "Room", exact: true })).toContainText("Kitchen");
    const save = sheet.getByRole("button", { name: /^Save/ });
    await expect(save).toBeDisabled();

    // Only what people choose for a kitchen; the rest is one step away (goal A3).
    await sheet.getByRole("button", { name: "Type", exact: true }).click();
    const types = page.getByRole("listbox");
    await expect(types.getByRole("option", { name: "Kitchen units" })).toBeVisible();
    await expect(types.getByRole("option", { name: "Toilet" })).toHaveCount(0);
    await expectUsable(page, "types of the room");
    await page.getByRole("button", { name: "Show all types" }).click();
    await expect(types.getByRole("option", { name: "Toilet" })).toHaveCount(1);
    await types.getByRole("option", { name: "Worktop" }).click();
    await expectUsable(page, "add sheet");

    // One save makes the item and its first alternative (goal A5), without a name.
    // A price belongs to a store, which can be added on the way.
    const storeName = `Tile Depot ${stamp}`;
    await sheet.getByLabel("Price (optional)").fill("39");
    await sheet.getByRole("button", { name: "Store (optional)", exact: true }).click();
    await page.getByRole("button", { name: "Add a store" }).click();
    const storeSheet = page.getByRole("dialog", { name: "Add store" });
    await storeSheet.getByLabel("Store name").fill(storeName);
    await expectUsable(page, "add a store on the way");
    await storeSheet.getByRole("button", { name: "Add store" }).click();
    await expect(storeSheet).toBeHidden();
    await expect(sheet.getByRole("button", { name: "Store (optional)", exact: true })).toContainText(
      storeName,
    );
    await sheet.getByRole("button", { name: "Save to Kitchen, Worktop" }).click();
    await expect(sheet).toBeHidden();
    await expect(page.getByRole("heading", { name: "Worktop", level: 1 })).toBeVisible();
    const first = page.getByRole("listitem").filter({ hasText: "Worktop 1" }).first();
    await expect(first).toContainText(storeName);
    await expect(first).toContainText("39.00");
    await page.getByRole("button", { name: "Add alternative" }).click();
    await expect(sheet.getByRole("button", { name: "Type", exact: true })).toContainText("Worktop");
    await expect(sheet.getByRole("radio", { name: "Alternative 2" })).toBeChecked();
    await page.keyboard.press("Escape");
    await page.goto(`${base}/rooms`);
    const items = page.getByRole("region", { name: /^(To choose|Chosen) / });
    await expect(items.getByRole("link", { name: "Worktop" })).toBeVisible();

    // Choose an alternative sold by one store (API: those screens have own specs).
    const { results: rooms } = await send<{ results: { id: string; name: string }[] }>(
      page, "GET", `${api}/rooms/`,
    );
    const kitchen = rooms.find((room) => room.name === "Kitchen")!;
    const { results: found } = await send<{ results: { id: string; category: string }[] }>(
      page, "GET", `${api}/requirements/`,
    );
    const worktop = found[0];
    const {
      results: [store],
    } = await send<{ results: { id: string }[] }>(page, "GET", `${api}/suppliers/`);
    const option = await send<{ id: string }>(page, "POST", `${api}/options/`, {
      name: "Oak 40mm",
      requirement: worktop.id,
    });
    const offer = await send<{ id: string }>(
      page, "POST", `${api}/options/${option.id}/offers/`, { supplier: store.id },
    );
    const { currency } = await send<{ currency: string }>(
      page, "GET", `/api/v1/projects/${project.id}/`,
    );
    await send(
      page, "POST", `${api}/options/${option.id}/offers/${offer.id}/prices/`,
      { amount: "42.00", currency, tax_basis: "inclusive", captured_on: "2026-01-02", source: "in_store" },
    );
    await send(page, "POST", `${api}/options/${option.id}/preferred-offer/`, {
      offer: offer.id,
    });
    // Goal F4: the item opens with its alternatives, and choosing is one press.
    await items.getByRole("link", { name: "Worktop" }).click();
    await page.getByRole("button", { name: "Choose this one: Oak 40mm" }).click();
    await expect(
      page.getByRole("button", { name: "Undo the choice of Oak 40mm" }),
    ).toBeVisible();
    await send(page, "POST", `${api}/requirements/`, {
      name: "Door handles",
      category: worktop.category,
      quantity: "4",
      unit: "each",
    });

    // Goal F1: what is chosen stands apart, with its price and progress.
    await page.goto(`${base}/rooms/${kitchen.id}`);
    const chosen = page.getByRole("region", { name: "Chosen 1" });
    const tile = chosen.getByRole("listitem").filter({ hasText: "Worktop" });
    await expect(tile).toContainText("Oak 40mm");
    await expect(tile).toContainText(`42.00 ${currency}`);
    await expect(page.getByRole("region", { name: "To choose 0" })).toBeVisible();
    await expect(page.getByText("1 of 1 chosen").first()).toBeVisible();
    await expectUsable(page, "room with items");

    // Goal F2: all items by room, type or status, and one room or type at a time.
    await page.goto(`${base}/requirements`);
    await expect(page.getByRole("region", { name: "Kitchen 1" })).toBeVisible();
    await expect(page.getByRole("region", { name: "No room 1" })).toBeVisible();
    await page.getByRole("button", { name: "By status" }).click();
    await expect(page.getByRole("region", { name: "To buy 1" })).toBeVisible();
    await page.getByRole("button", { name: "By type" }).click();
    await expect(page.getByRole("region", { name: "Worktop 2" })).toBeVisible();
    await page.getByLabel("Room", { exact: true }).selectOption({ label: "Kitchen" });
    await expect(page.getByRole("region", { name: "Worktop 1" })).toBeVisible();
    await expectUsable(page, "all items");
    await page.goto(`${base}/rooms/${kitchen.id}`);

    // Give the loose item a room.
    const switcher = page.getByRole("navigation", { name: "Choose a room" });
    await switcher.getByRole("link", { name: /No room/ }).click();
    await expect(page).toHaveURL(/\/rooms\/?\?unassigned=1$/);
    await page.getByRole("button", { name: "Choose a room for Door handles" }).click();
    await page.getByRole("menuitem", { name: "Bathroom" }).click();
    await expect(page.getByText("Every item has a room.")).toBeVisible();
    await expectUsable(page, "no loose items");

    // Room → item → store: three clicks, all by keyboard.
    await switcher.getByRole("link", { name: /Kitchen/ }).press("Enter");
    await expect(
      page.getByRole("heading", { name: "Kitchen", level: 1 }),
    ).toBeVisible();
    await items.getByRole("link", { name: "Worktop" }).press("Enter");
    await expect(
      page.getByRole("heading", { name: "Worktop", level: 1 }),
    ).toBeVisible();
    await expectUsable(page, "item page");
    await page
      .getByRole("list", { name: "Where to buy" })
      .getByRole("link", { name: storeName })
      .press("Enter");
    await expect(page).toHaveURL(new RegExp(`/suppliers/${store.id}/?$`));

    // `/rooms` returns to the last room; a room link survives a refresh.
    await page.goto(`${base}/rooms`);
    await expect(page).toHaveURL(new RegExp(`/rooms/${kitchen.id}/?$`));
    await page.reload();
    await expect(items.getByRole("link", { name: "Worktop" })).toBeVisible();

    // A dismissed sheet returns the focus to its button.
    await inBar.click();
    await expect(sheet.getByRole("button", { name: "Room", exact: true })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(sheet).toBeHidden();
    await expect(inBar).toBeFocused();
    await switcher.getByRole("link", { name: /Bathroom/ }).click();
    await expect(items.getByRole("link", { name: "Door handles" })).toBeVisible();

    // A builder without price access sees approved items, no prices, no notes.
    const builderEmail = `rooms-builder-${stamp}@example.com`;
    const invitation = await send<{ invitation_token: string }>(
      page, "POST", `${api}/invitations/`, { email: builderEmail, role: "builder" },
    );
    const builderContext = await browser.newContext({ viewport });
    const builder = await builderContext.newPage();
    await builder.goto(`/invite/${invitation.invitation_token}`);
    await builder.getByLabel("Display name").fill("Rooms Builder");
    await builder.getByLabel("Password").fill(BUILDER_PASSWORD);
    await builder
      .getByRole("button", { name: "Accept invitation and create account" })
      .click();
    await expect(builder).toHaveURL(/\/login/);
    await signIn(builder, builderEmail, BUILDER_PASSWORD);
    await expect(builder).toHaveURL(/\/requirements\/?$/);
    await builder.goto(`${base}/rooms/${kitchen.id}`);
    // Asked for directly: a page that is left drops the bodies of its responses.
    const answer = await builder.request.get(`${api}/room-items/?room=${kitchen.id}`);
    expect(answer.status()).toBe(200);
    const body = await answer.text();
    expect(body).toContain("Oak 40mm");
    expect(body).not.toContain("42.0");
    expect(body).not.toContain("internal_notes");
    const shared = builder.getByRole("region", { name: "Chosen 1" });
    await expect(shared).toContainText("Oak 40mm");
    await expect(shared).not.toContainText(currency);
    await expect(
      builder.getByRole("button", { name: /^Add|Room options/ }),
    ).toHaveCount(0);
    await expectUsable(builder, "builder room");
    await builderContext.close();
    await context.close();
  });
}
