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

    // Add the first item where it belongs.
    await page.getByRole("button", { name: "Add item" }).click();
    const sheet = page.getByRole("dialog", { name: "Add item" });
    await sheet.getByLabel("Renovation item").fill("Worktop");
    await sheet.getByLabel("Renovation type").selectOption({ index: 1 });
    await expect(sheet.getByLabel("Room")).toHaveValue(/.+/);
    await expectUsable(page, "add item sheet");
    await sheet.getByRole("button", { name: "Create item" }).click();
    const items = page.getByRole("list", { name: "Items", exact: true });
    await expect(items.getByRole("link", { name: "Worktop" })).toBeVisible();

    // Decide on a product sold by one store (API: those screens have own specs).
    const { results: rooms } = await send<{ results: { id: string; name: string }[] }>(
      page, "GET", `${api}/rooms/`,
    );
    const kitchen = rooms.find((room) => room.name === "Kitchen")!;
    const { results: found } = await send<{ results: { id: string; category: string }[] }>(
      page, "GET", `${api}/requirements/`,
    );
    const worktop = found[0];
    const storeName = `Tile Depot ${stamp}`;
    const store = await send<{ id: string }>(page, "POST", `${api}/suppliers/`, {
      name: storeName,
    });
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
    const decision = await send<{ id: string }>(
      page, "POST", `${api}/requirements/${worktop.id}/decisions/`,
      { option: option.id, quantity: "1" },
    );
    await send(page, "POST", `${api}/decisions/${decision.id}/approve/`, {});
    await send(page, "POST", `${api}/requirements/`, {
      name: "Door handles",
      category: worktop.category,
      quantity: "4",
      unit: "each",
    });

    // The room shows the choice, price, store and progress. Filters narrow it.
    await page.reload();
    const row = items.getByRole("listitem").filter({ hasText: "Worktop" });
    await expect(row).toContainText(`Oak 40mm, ${storeName}`);
    await expect(row).toContainText(`42.00 ${currency}`);
    await expect(page.getByText("1 of 1 decided").first()).toBeVisible();
    await expectUsable(page, "room with items");
    await page.getByRole("radio", { name: /Needs decision/ }).check({ force: true });
    await expect(page.getByText("Nothing here right now.")).toBeVisible();
    await page.getByRole("radio", { name: /To buy/ }).check({ force: true });
    await expect(row).toBeVisible();

    // Give the loose item a room.
    const switcher = page.getByRole("navigation", { name: "Choose a room" });
    await switcher.getByRole("link", { name: /No room/ }).click();
    await expect(page).toHaveURL(/\/rooms\/?\?unassigned=1$/);
    await page.getByRole("button", { name: "Assign room to Door handles" }).click();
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

    // The Add menu adds in place and returns focus when dismissed.
    const add = page.getByRole("button", { name: "Add", exact: true });
    await add.click();
    await page
      .getByRole(viewport.width < 768 ? "button" : "menuitem", {
        name: "Room",
        exact: true,
      })
      .click();
    const roomSheet = page.getByRole("dialog", { name: "Add room" });
    await roomSheet.getByLabel("Room name").click();
    await page.keyboard.press("Escape");
    await expect(roomSheet).toBeHidden();
    await expect(add).toBeFocused();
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
    const response = builder.waitForResponse(/\/room-items\//);
    await builder.goto(`${base}/rooms/${kitchen.id}`);
    const body = await (await response).text();
    expect(body).not.toContain("42.0");
    expect(body).not.toContain("internal_notes");
    const shared = builder.getByRole("list", { name: "Items", exact: true });
    await expect(shared).toContainText("Oak 40mm");
    await expect(shared).not.toContainText(currency);
    await expect(
      builder.getByRole("button", { name: /Add item|Add room|Room options/ }),
    ).toHaveCount(0);
    await expectUsable(builder, "builder room");
    await builderContext.close();
    await context.close();
  });
}
