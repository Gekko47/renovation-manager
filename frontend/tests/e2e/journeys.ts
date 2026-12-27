import { expect, type Locator, type Page } from "@playwright/test";

/** Steps that several journeys share. Each one starts and ends on a settled page. */

/** 8x6 red PNG generated with Pillow (valid CRCs; verify() must pass). */
export const PHOTO = {
  name: "photo.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAGCAIAAABxZ0isAAAAEklEQVR4nGP8z4AdMOEQp4sEAJiFAQtsMIKbAAAAAElFTkSuQmCC",
    "base64",
  ),
};

type Right = "Can see prices" | "Can see the budget" | "Can see orders";

/** Invites a builder from the open Members page; returns the path of the link. */
export async function inviteBuilder(
  page: Page,
  email: string,
  rights: Right[] = [],
): Promise<string> {
  await page.getByRole("button", { name: "Invite", exact: true }).click();
  const sheet = page.getByRole("dialog");
  await sheet.getByLabel("Email address").fill(email);
  await sheet.getByRole("radio", { name: "Builder" }).check({ force: true });
  for (const right of rights) await sheet.getByLabel(right).check();
  await sheet.getByRole("button", { name: "Create invitation" }).click();
  const box = page.getByTestId("invitation-link");
  await expect(box).toBeVisible();
  // The link is a paragraph of its own; the text of the whole box has no separators.
  const text = (await box.locator("p").nth(1).textContent()) ?? "";
  const path = text.trim().match(/\/invite\/[^\s]+/)?.[0] ?? "";
  expect(path).toContain("/invite/");
  await sheet.getByRole("button", { name: "Close" }).click();
  await expect(sheet).toBeHidden();
  return path;
}

/** Accepts an invitation as a new account and signs in; ends on the builder's items. */
export async function joinAsBuilder(
  page: Page,
  invitePath: string,
  { email, password, name }: { email: string; password: string; name: string },
): Promise<void> {
  await page.goto(invitePath);
  await expect(
    page.getByRole("heading", { name: "Accept invitation" }),
  ).toBeVisible();
  await page.getByLabel("Display name").fill(name);
  await page.getByLabel("Password").fill(password);
  await page
    .getByRole("button", { name: "Accept invitation and create account" })
    .click();
  // Accepting creates the account but starts no session.
  await expect(page).toHaveURL(/\/login\/?\?next=/);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/requirements\/?$/);
}

/** Removes a member from the open Members page. */
export async function removeMember(page: Page, email: string): Promise<void> {
  const row = page.getByRole("listitem").filter({ hasText: email });
  await row.getByRole("button", { name: /^Options for/ }).click();
  await page.getByRole("menuitem", { name: "Remove from project" }).click();
  const dialog = page.getByRole("dialog");
  const response = page.waitForResponse((entry) =>
    entry.url().includes("/revoke/"),
  );
  await dialog.getByRole("button", { name: "Remove", exact: true }).click();
  expect((await response).status()).toBe(200);
  await expect(dialog).toBeHidden();
  await expect(row).toHaveCount(0);
}

export async function addStore(
  page: Page,
  projectId: string,
  name: string,
): Promise<void> {
  await page.goto(`/projects/${projectId}/suppliers`);
  await page.getByRole("button", { name: "Add store" }).click();
  const sheet = page.getByRole("dialog", { name: "Add store" });
  await sheet.getByLabel("Store name").fill(name);
  await sheet.getByLabel("Type of store").selectOption("retailer");
  await sheet.getByRole("button", { name: "Add store" }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByRole("link", { name })).toBeVisible();
}

async function send<T>(page: Page, path: string, data?: object): Promise<T> {
  const csrf = (await page.context().cookies()).find(({ name }) => name === "csrftoken");
  const response = await page.request.fetch(`/api/v1/projects/${path}`, {
    method: data ? "POST" : "GET",
    data,
    headers: { "X-CSRFToken": csrf?.value ?? "", Referer: page.url() },
  });
  expect(response.ok(), `${path}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

/**
 * Puts a named item in the first room and opens it. This is preparation: adding
 * on screen has journeys of its own (a-rooms, a-requirements, a-capture).
 */
export async function addItem(
  page: Page,
  projectId: string,
  name: string,
  quantity = "1",
): Promise<string> {
  type List = { results: { id: string }[] };
  const { results: rooms } = await send<List>(page, `${projectId}/rooms/`);
  const { results: types } = await send<List>(page, `${projectId}/categories/`);
  const room =
    rooms[0] ??
    (await send(page, `${projectId}/rooms/`, { name: "Kitchen", room_type: "kitchen" }));
  const { id } = await send<{ id: string }>(page, `${projectId}/requirements/`, {
    name,
    room: room.id,
    category: types[0].id,
    quantity,
    unit: "each",
  });
  await page.goto(`/projects/${projectId}/requirements/${id}`);
  await expect(page.getByRole("heading", { name, level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Alternatives" })).toBeVisible();
  return id;
}

/** Chooses a room or type in the Add form; `scope` is its sheet or the page. */
export async function pick(
  scope: Page | Locator,
  label: "Room" | "Type" | "Store (optional)",
  option: string,
): Promise<void> {
  const page = "page" in scope ? scope.page() : scope;
  const list = page.getByRole("option", { name: option }).first();
  // Choosing a room opens the types at once.
  if (!(await list.isVisible())) {
    await scope.getByRole("button", { name: label, exact: true }).click();
  }
  await list.click();
  if (label !== "Room") await expect(page.getByRole("listbox")).toHaveCount(0);
}

/** Adds an alternative to the open item, whose room and type are filled in already. */
export async function addAlternative(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: "Add alternative" }).click();
  const sheet = page.getByRole("dialog", { name: "Add", exact: true });
  await sheet.getByLabel("Name (optional)", { exact: true }).fill(name);
  await sheet.getByRole("button", { name: /^Save to / }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByRole("link", { name })).toBeVisible();
}

/** Adds a store with its price to the open alternative. */
export async function addStorePrice(
  page: Page,
  store: string,
  price: string,
): Promise<void> {
  await page.getByRole("button", { name: "Add store" }).click();
  const sheet = page.getByRole("dialog", { name: "Add store" });
  await sheet
    .getByLabel("Store", { exact: true })
    .selectOption({ label: store });
  await sheet.getByLabel(/^Price per unit/).fill(price);
  await sheet.getByRole("button", { name: "Add store" }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByRole("link", { name: store })).toBeVisible();
  await expect(page.getByText(/^Seen /)).toBeVisible();
}

/** Chooses an alternative of the open item, as someone who may decide. */
export async function chooseAlternative(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: `Choose this one: ${name}` }).click();
  await expect(page.getByText(`${name} is chosen.`)).toBeVisible();
  await expect(
    page.getByRole("button", { name: `Undo the choice of ${name}` }),
  ).toBeVisible();
}

/** Uploads a photo from an open "Photos" section and waits until it is processed. */
export async function addPhoto(page: Page, name: string): Promise<void> {
  await page.getByRole("button", { name: "Add photo" }).click();
  const sheet = page.getByRole("dialog", { name: "Add photo" });
  await sheet.getByLabel("Choose photo").setInputFiles(PHOTO);
  await sheet.getByLabel("Name", { exact: true }).fill(name);
  await sheet.getByRole("button", { name: "Upload", exact: true }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByText(name)).toBeVisible();
  await expect(page.getByText("Processing…")).toHaveCount(0, {
    timeout: 15_000,
  });
}
