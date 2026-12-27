import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink, createProject } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

import {
  addAlternative,
  addStore,
  addStorePrice,
  approveProduct,
  inviteBuilder,
  joinAsBuilder,
} from "./journeys";

// Filename sorts before auth.spec.ts (which enables MFA on the seeded user).
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
}

async function expectNoAxeViolations(page: Page) {
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
}

function isoDate(daysFromNow: number): string {
  const d = new Date(Date.now() + daysFromNow * 86_400_000);
  return d.toISOString().slice(0, 10);
}

async function scheduleDelivery(page: Page, day: string) {
  await page.getByRole("button", { name: "Schedule delivery" }).click();
  const sheet = page.getByRole("dialog", { name: "Schedule delivery" });
  await sheet.getByLabel("Expected on").fill(day);
  await sheet.getByRole("button", { name: "Schedule delivery" }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByText(/^Expected /)).toBeVisible();
}

/** Leaving the quantity alone means everything arrived. */
async function receiveDelivery(page: Page, item: string, quantity?: string) {
  await page.getByRole("button", { name: "Mark as received" }).click();
  const sheet = page.getByRole("dialog", { name: "Mark as received" });
  if (quantity) await sheet.getByLabel(item).fill(quantity);
  await sheet.getByRole("button", { name: "Save delivery" }).click();
  await expect(sheet).toBeHidden();
}

test("phase 9 journey: create -> place -> schedule -> partial receive -> full receive; builder gating; axe desktop+360px", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase9 ${stamp}`;
  const supplierName = `E2E Supplier ${stamp}`;
  const reqName = `E2E Order Req ${stamp}`;
  const optionName = `E2E Order Option ${stamp}`;

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  const projectId = await createProject(page, projectName);

  // Supplier.
  await addStore(page, projectId, supplierName);

  // Requirement (qty 2) + option + offer + price.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("2");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await page.getByRole("link", { name: reqName }).click();
  await addAlternative(page, optionName);
  await page.getByRole("link", { name: optionName }).click();
  await addStorePrice(page, supplierName, "10");

  // Approve the product.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("link", { name: reqName }).click();
  await approveProduct(page, optionName);

  // Create order from approved items.
  await page.goto(`/projects/${projectId}/orders`);
  await page.getByRole("button", { name: "New order" }).click();
  const newOrder = page.getByRole("dialog", { name: "New order" });
  await newOrder.getByLabel("Store").selectOption({ label: supplierName });
  // The items this store sells are ticked already, at its current price.
  await expect(
    newOrder.getByRole("checkbox", { name: new RegExp(reqName) }),
  ).toBeChecked();
  await expectNoAxeViolations(page);
  await newOrder.getByRole("button", { name: "Create order" }).click();
  await expect(page).toHaveURL(
    new RegExp(`/projects/${projectId}/orders/[0-9a-f-]{36}`),
  );
  const orderUrl = page.url();
  await expect(
    page.getByRole("heading", { name: `${supplierName}, PO-0001` }),
  ).toBeVisible();
  await expect(page.getByText("Order total")).toBeVisible();
  await expectNoAxeViolations(page);

  // Place the order (confirmation dialog states consequences).
  await page.getByRole("button", { name: "Place order" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Place order" })
    .click();
  await expect(page.getByText("Ordered", { exact: true })).toBeVisible();

  // Schedule a delivery for the full quantity, receive half.
  await scheduleDelivery(page, isoDate(1));
  await receiveDelivery(page, optionName, "1");
  await expect(
    page.getByText("Partly delivered", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText(`${optionName}: 1 of 2`)).toBeVisible();

  // Requirement progression is visible on its page.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByText("Partially delivered").first()).toBeVisible();

  // Schedule + receive the remainder -> delivered.
  await page.goto(`/projects/${projectId}/orders`);
  await page.getByRole("link", { name: supplierName }).click();
  // Only what is still missing is proposed.
  await scheduleDelivery(page, isoDate(2));
  await receiveDelivery(page, optionName);
  await expect(page.getByText("Delivered", { exact: true })).toBeVisible();
  await expectNoAxeViolations(page);

  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("link", { name: reqName }).click();
  await page.getByText("History", { exact: true }).click();
  await expect(
    page.getByText(/Partially delivered → Delivered/).first(),
  ).toBeVisible();

  // 360px: order detail still usable + axe clean.
  await page.goto(orderUrl);
  await page.setViewportSize({ width: 360, height: 740 });
  await expect(
    page.getByRole("heading", { name: `${supplierName}, PO-0001` }),
  ).toBeVisible();
  await expectNoAxeViolations(page);
  await page.setViewportSize({ width: 1280, height: 800 });

  // Builder WITH orders.view: read-only orders, prices hidden.
  await clickMenuLink(page, "Members");
  const builderEmail = `order-builder-${stamp}@example.com`;
  const invitePath = await inviteBuilder(page, builderEmail, [
    "Can see orders",
  ]);

  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await joinAsBuilder(builderPage, invitePath, {
    email: builderEmail,
    password: "builder-password-12345",
    name: "E2E Order Builder",
  });
  await builderPage.goto(`/projects/${projectId}/orders`);
  await expect(
    builderPage.getByRole("link", { name: /PO-0001/ }),
  ).toBeVisible();
  await builderPage.getByRole("link", { name: /PO-0001/ }).click();
  await expect(
    builderPage.getByText("Prices have not been shared with you."),
  ).toBeVisible();
  await expect(
    builderPage.getByRole("button", { name: "Place order" }),
  ).toHaveCount(0);
  await expectNoAxeViolations(builderPage);
  await builderContext.close();

  // Builder WITHOUT orders.view: no Orders nav link, direct visit denied.
  await clickMenuLink(page, "Members");
  const deniedEmail = `order-denied-${stamp}@example.com`;
  const deniedPath = await inviteBuilder(page, deniedEmail);
  const deniedContext = await browser.newContext();
  const deniedPage = await deniedContext.newPage();
  await joinAsBuilder(deniedPage, deniedPath, {
    email: deniedEmail,
    password: "builder-password-12345",
    name: "E2E Denied Builder",
  });
  await deniedPage.goto(`/projects/${projectId}/orders`);
  await expect(
    deniedPage.getByText("Orders have not been shared with you."),
  ).toBeVisible();
  await expect(
    deniedPage
      .getByRole("navigation", { name: "Project" })
      .getByRole("link", { name: "Orders" }),
  ).toHaveCount(0);
  await deniedContext.close();
});
