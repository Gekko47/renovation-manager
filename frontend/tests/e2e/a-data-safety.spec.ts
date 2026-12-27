import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { inviteBuilder, joinAsBuilder } from "./journeys";
import { clickMenuLink, createProject } from "./navigation";

// Phase R6 (ADR 0067): edit conflicts, sign-in lockout, export and archiving.
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";

async function signIn(page: Page, email = EMAIL, password = PASSWORD) {
  await page.goto("/login");
  await submitSignIn(page, email, password);
  await expect(page).toHaveURL(/\/projects/);
}

async function submitSignIn(page: Page, email: string, password: string) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

async function expectNoAxeViolations(page: Page) {
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
}

async function openEdit(page: Page) {
  await page.getByRole("button", { name: "Item options" }).click();
  await page.getByRole("menuitem", { name: "Edit item" }).click();
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByLabel("Renovation item")).toBeVisible();
  return sheet;
}

test("two people edit the same item and neither loses work unnoticed", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  await signIn(page);
  const projectId = await createProject(page, `E2E Conflict ${stamp}`);
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill("Wall tiles");
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Create item" }).click();
  await page.getByRole("link", { name: "Wall tiles" }).click();
  await expect(page.getByRole("heading", { name: "Wall tiles" })).toBeVisible();

  const context = await browser.newContext({
    storageState: await page.context().storageState(),
    reducedMotion: "reduce",
  });
  const other = await context.newPage();
  await other.goto(page.url());

  const mine = await openEdit(page);
  const theirs = await openEdit(other);
  await theirs.getByLabel("Renovation item").fill("Wall tiles, white");
  await theirs.getByRole("button", { name: "Save item" }).click();
  await expect(theirs).toBeHidden();

  await mine.getByLabel("Renovation item").fill("Wall tiles, green");
  await mine.getByRole("button", { name: "Save item" }).click();
  await expect(mine.getByText("Nothing was saved yet.")).toBeVisible();
  await expectNoAxeViolations(page);

  await mine.getByRole("button", { name: "Show their version" }).click();
  await expect(mine.getByLabel("Renovation item")).toHaveValue(
    "Wall tiles, white",
  );
  await mine.getByLabel("Renovation item").fill("Wall tiles, blue");
  await mine.getByRole("button", { name: "Save item" }).click();
  await expect(mine).toBeHidden();
  await expect(
    page.getByRole("heading", { name: "Wall tiles, blue" }),
  ).toBeVisible();

  await context.close();
});

test("export downloads, and archiving closes the project for the builder", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const email = `archive-builder-${stamp}@example.com`;
  const password = "builder-password-12345";
  await signIn(page);
  const projectId = await createProject(page, `E2E Archive ${stamp}`);
  await clickMenuLink(page, "Members");
  const invitePath = await inviteBuilder(page, email);
  const context = await browser.newContext({ reducedMotion: "reduce" });
  const builder = await context.newPage();
  await joinAsBuilder(builder, invitePath, {
    email,
    password,
    name: "E2E Archive Builder",
  });

  await page.goto(`/projects/${projectId}/settings`);
  await page.getByRole("button", { name: "Prepare download" }).click();
  const link = page.getByRole("link", { name: /^Download zip/ });
  await expect(link).toBeVisible({ timeout: 60_000 });
  await expectNoAxeViolations(page);
  const href = (await link.getAttribute("href")) ?? "";
  const file = await page.request.get(href);
  expect(file.status()).toBe(200);
  expect((await file.body()).subarray(0, 2).toString()).toBe("PK");
  expect((await builder.request.get(href)).status()).toBe(403);

  await page.getByRole("button", { name: "Archive project" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Archive project" })
    .click();
  await expect(
    page.getByRole("button", { name: "Restore project" }),
  ).toBeVisible();
  await builder.goto(`/projects/${projectId}/requirements`);
  await expect(
    builder.getByText(/The owner may have archived it/),
  ).toBeVisible();
  await expectNoAxeViolations(builder);

  await page.getByRole("button", { name: "Restore project" }).click();
  await expect(
    page.getByRole("button", { name: "Archive project" }),
  ).toBeVisible();
  await builder.reload();
  await expect(
    builder.getByRole("heading", { name: "Approved selections" }),
  ).toBeVisible();
  await context.close();
});

test("wrong passwords lock the sign-in for a minute, then it works again", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const email = process.env.E2E_SPA_EMAIL ?? "spa@example.com";
  const password = process.env.E2E_SPA_PASSWORD ?? "spa-password-12345";
  await page.goto("/login");
  for (let attempt = 0; attempt < 5; attempt += 1) {
    const answer = page.waitForResponse((entry) =>
      entry.url().includes("/auth/login/"),
    );
    await submitSignIn(page, email, "not-the-password");
    await answer;
  }
  // Even the right password waits now.
  await submitSignIn(page, email, password);
  await expect(page.getByText(/Too many wrong passwords/)).toBeVisible();
  await page.waitForTimeout(61_000);
  await submitSignIn(page, email, password);
  await expect(page).toHaveURL(/\/projects/);
});
