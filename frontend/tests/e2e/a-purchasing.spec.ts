import AxeBuilder from "@axe-core/playwright";
import { clickMenuLink } from "./navigation";
import { expect, test, type Page } from "@playwright/test";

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
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  // Supplier.
  await page.goto(`/projects/${projectId}/suppliers`);
  await page.getByRole("button", { name: "Add store" }).click();
  await page.getByLabel("Supplier name").fill(supplierName);
  await page
    .getByLabel("Supplier type", { exact: true })
    .selectOption("retailer");
  await page.getByRole("button", { name: "Create supplier" }).click();
  await expect(page.getByRole("link", { name: supplierName })).toBeVisible();

  // Requirement (qty 2) + option + offer + price.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("2");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await page.getByRole("link", { name: reqName }).click();
  await page.getByRole("button", { name: "Add alternative" }).click();
  await page.getByLabel("Alternative name").fill(optionName);
  await page.getByRole("button", { name: "Create alternative" }).click();
  await expect(page.getByRole("link", { name: optionName })).toBeVisible();
  await page.getByRole("link", { name: optionName }).click();
  await page
    .getByLabel("Supplier", { exact: true })
    .selectOption({ label: supplierName });
  await page.getByRole("button", { name: "Create offer" }).click();
  await page.getByLabel("Amount").fill("10");
  await page.getByLabel("Currency").fill("GBP");
  await page.getByRole("button", { name: "Add price" }).click();

  // Propose + approve the decision.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("link", { name: reqName }).click();
  await page.getByLabel("Option", { exact: true }).selectOption({ index: 1 });
  await page.getByRole("button", { name: "Propose decision" }).click();
  await expect(page.getByText(/proposed/).first()).toBeVisible();
  await page.getByRole("button", { name: "Approve" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve decision" })
    .click();
  await expect(page.getByText(/approved/).first()).toBeVisible();

  // Create order from approved items.
  await page.goto(`/projects/${projectId}/orders`);
  await expect(
    page.getByRole("heading", { name: "Purchase orders" }),
  ).toBeVisible();
  await page.getByLabel("Supplier").selectOption({ label: supplierName });
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Create order" }).click();
  await expect(page).toHaveURL(
    new RegExp(`/projects/${projectId}/orders/[0-9a-f-]{36}`),
  );
  const orderUrl = page.url();
  await expect(page.getByRole("heading", { name: "PO-0001" })).toBeVisible();
  await expect(page.getByText(/Computed total/)).toBeVisible();
  await expectNoAxeViolations(page);

  // Place the order (confirmation dialog states consequences).
  await page.getByRole("button", { name: "Place order" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Place order" })
    .click();
  await expect(page.getByText(/Status: ordered/)).toBeVisible();

  // Schedule a delivery for the full quantity, receive half.
  await page.getByLabel("Expected on").fill(isoDate(1));
  await page.getByRole("button", { name: "Schedule delivery" }).click();
  await expect(page.getByText(/Expected .*scheduled/)).toBeVisible();
  await page.getByLabel("Received qty").fill("1");
  await page.getByRole("button", { name: "Receive" }).click();
  await expect(
    page.getByText(/partially_delivered|partially delivered/).first(),
  ).toBeVisible();

  // Requirement progression is visible on its page.
  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByText("Partially delivered").first()).toBeVisible();

  // Schedule + receive the remainder -> delivered.
  await page.goto(`/projects/${projectId}/orders`);
  await page.getByRole("link", { name: "PO-0001" }).click();
  await page.getByLabel("Expected on").fill(isoDate(2));
  await page.getByLabel(/Expected qty/).fill("1");
  await page.getByRole("button", { name: "Schedule delivery" }).click();
  await expect(page.getByText(/Expected .*scheduled/).first()).toBeVisible();
  await page.getByLabel("Received qty").fill("1");
  await page.getByRole("button", { name: "Receive" }).click();
  await expect(page.getByText(/Status: delivered/)).toBeVisible();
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
  await expect(page.getByRole("heading", { name: "PO-0001" })).toBeVisible();
  await expectNoAxeViolations(page);
  await page.setViewportSize({ width: 1280, height: 800 });

  // Builder WITH orders.view: read-only orders, prices hidden.
  await clickMenuLink(page, "Members");
  const builderEmail = `order-builder-${stamp}@example.com`;
  await page.getByLabel("Email address").fill(builderEmail);
  await page.getByLabel("Role", { exact: true }).selectOption("builder");
  await page.getByLabel(/Can view orders/).check();
  await page.getByRole("button", { name: "Send invitation" }).click();
  const linkBox = page.getByTestId("invitation-link");
  await expect(linkBox).toBeVisible();
  const linkText = (
    (await linkBox.locator("p").nth(1).textContent()) ?? ""
  ).trim();
  const invitePath = linkText.match(/\/invite\/[^\s]+/)?.[0] ?? "";
  expect(invitePath).toContain("/invite/");

  const builderContext = await browser.newContext();
  const builderPage = await builderContext.newPage();
  await builderPage.goto(invitePath);
  await builderPage.getByLabel("Display name").fill("E2E Order Builder");
  await builderPage.getByLabel("Password").fill("builder-password-12345");
  await builderPage
    .getByRole("button", { name: "Accept invitation and create account" })
    .click();
  await expect(builderPage).toHaveURL(/\/login\/?\?next=/);
  await builderPage.getByLabel("Email").fill(builderEmail);
  await builderPage.getByLabel("Password").fill("builder-password-12345");
  await builderPage.getByRole("button", { name: "Sign in" }).click();
  await expect(builderPage).toHaveURL(
    new RegExp(`/projects/${projectId}/requirements/?$`),
  );
  await builderPage.goto(`/projects/${projectId}/orders`);
  await expect(
    builderPage.getByRole("link", { name: "PO-0001" }),
  ).toBeVisible();
  await builderPage.getByRole("link", { name: "PO-0001" }).click();
  await expect(builderPage.getByText(/Prices are hidden/)).toBeVisible();
  await expect(
    builderPage.getByRole("button", { name: "Place order" }),
  ).toHaveCount(0);
  await expectNoAxeViolations(builderPage);
  await builderContext.close();

  // Builder WITHOUT orders.view: no Orders nav link, direct visit denied.
  await clickMenuLink(page, "Members");
  const deniedEmail = `order-denied-${stamp}@example.com`;
  await page.getByLabel("Email address").fill(deniedEmail);
  await page.getByLabel("Role", { exact: true }).selectOption("builder");
  const ordersFlag = page.getByLabel(/Can view orders/);
  if (await ordersFlag.isChecked()) await ordersFlag.uncheck();
  await page.getByRole("button", { name: "Send invitation" }).click();
  const deniedBox = page.getByTestId("invitation-link");
  await expect(deniedBox).toBeVisible();
  const deniedText = (
    (await deniedBox.locator("p").nth(1).textContent()) ?? ""
  ).trim();
  const deniedPath = deniedText.match(/\/invite\/[^\s]+/)?.[0] ?? "";
  const deniedContext = await browser.newContext();
  const deniedPage = await deniedContext.newPage();
  await deniedPage.goto(deniedPath);
  await deniedPage.getByLabel("Display name").fill("E2E Denied Builder");
  await deniedPage.getByLabel("Password").fill("builder-password-12345");
  await deniedPage
    .getByRole("button", { name: "Accept invitation and create account" })
    .click();
  await deniedPage.getByLabel("Email").fill(deniedEmail);
  await deniedPage.getByLabel("Password").fill("builder-password-12345");
  await deniedPage.getByRole("button", { name: "Sign in" }).click();
  await expect(deniedPage).toHaveURL(
    new RegExp(`/projects/${projectId}/requirements/?$`),
  );
  await deniedPage.goto(`/projects/${projectId}/orders`);
  await expect(deniedPage.getByText(/do not have permission/i)).toBeVisible();
  await expect(
    deniedPage
      .getByRole("navigation", { name: "Project" })
      .getByRole("link", { name: "Orders" }),
  ).toHaveCount(0);
  await deniedContext.close();
});
