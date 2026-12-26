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

test("phase 14 journey: URL import suggestions, per-field Use this, no auto-save; feature-off, axe desktop+360px", async ({
  page,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase14 ${stamp}`;
  const reqName = `E2E Import Req ${stamp}`;
  const optionName = `E2E Original Option ${stamp}`;
  const mockUrl = "https://example.com/tap";
  const jobId = "0f0f0f0f-0f0f-4f0f-8f0f-0f0f0f0f0f0f";

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("1");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();

  await page.getByRole("button", { name: "Add alternative" }).click();
  await page.getByLabel("Alternative name", { exact: true }).fill(optionName);
  await page
    .getByLabel("Manufacturer (optional)", { exact: true })
    .fill("Original Maker");
  await page.getByLabel("SKU (optional)", { exact: true }).fill("ORIG-1");
  await page.getByRole("button", { name: "Create alternative" }).click();
  await expect(page.getByRole("link", { name: optionName })).toBeVisible();
  await page.getByRole("link", { name: optionName }).click();
  await expect(page.getByRole("heading", { name: optionName })).toBeVisible();
  const optId = page.url().match(/\/options\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(optId).toHaveLength(36);

  const optionNameInput = page.getByLabel("Alternative name", { exact: true });
  const manufacturerInput = page.getByLabel("Manufacturer (optional)", {
    exact: true,
  });
  const skuInput = page.getByLabel("SKU (optional)", { exact: true });
  const barcodeInput = page.getByLabel("Barcode (optional)", { exact: true });
  const importUrlInput = page.getByLabel("Product page URL for import", {
    exact: true,
  });

  const optionWrites: string[] = [];
  page.on("request", (request) => {
    const method = request.method();
    if (method !== "PATCH" && method !== "POST") return;
    const path = new URL(request.url()).pathname;
    if (path.includes(`/projects/${projectId}/options/`))
      optionWrites.push(`${method} ${path}`);
  });

  // Feature-off (the default): backend returns 404; the UI explains it and stays usable.
  await importUrlInput.fill(mockUrl);
  await page
    .getByRole("button", { name: "Import from URL", exact: true })
    .click();
  await expect(
    page.getByText("URL import is not enabled for this server."),
  ).toBeVisible();
  await expect(optionNameInput).toHaveValue(optionName);

  // Happy path mocked at the browser boundary (no real third-party fetch).
  const jobBase = {
    id: jobId,
    project: projectId,
    requested_by: "00000000-0000-4000-8000-000000000000",
    url: mockUrl,
    result: {},
    error_code: "",
    completed_at: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  };
  const succeededResult = {
    schema_version: 1,
    title: "Page title",
    og: {
      title: "OG tap",
      description: "A brushed mixer tap.",
      image_url: "https://cdn.example.com/tap.jpg",
    },
    product: {
      name: "Brushed Tap",
      brand: "Suggested Brand",
      sku: "TAP-1",
      gtin: "5901234123457",
      price: "129.9900",
      price_currency: "EUR",
    },
  };
  let postedUrl = "";
  let importGetCalls = 0;

  await page.route(/\/api\/v1\/projects\/[^/]+\/imports\/$/, async (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON() as { url?: string };
      postedUrl = body.url ?? "";
      await route.fulfill({
        status: 202,
        contentType: "application/json",
        body: JSON.stringify({ ...jobBase, status: "pending" }),
      });
      return;
    }
    await route.continue();
  });
  await page.route(
    new RegExp(`/api/v1/projects/${projectId}/imports/${jobId}/$`),
    async (route) => {
      if (route.request().method() === "GET") {
        importGetCalls += 1;
        const payload =
          importGetCalls === 1
            ? { ...jobBase, status: "running" }
            : {
                ...jobBase,
                status: "succeeded",
                result: succeededResult,
                completed_at: "2026-01-01T00:00:10Z",
              };
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(payload),
        });
        return;
      }
      await route.continue();
    },
  );

  await importUrlInput.fill(mockUrl);
  await page
    .getByRole("button", { name: "Import from URL", exact: true })
    .click();
  await expect(page.getByText("Importing page…")).toBeVisible();
  await expect(page.getByText("Brushed Tap", { exact: true })).toBeVisible();
  expect(postedUrl).toBe(mockUrl);
  expect(importGetCalls).toBeGreaterThanOrEqual(2);

  // Suggestions never overwrite saved/entered form values automatically.
  await expect(optionNameInput).toHaveValue(optionName);
  await expect(manufacturerInput).toHaveValue("Original Maker");
  await expect(skuInput).toHaveValue("ORIG-1");
  await expect(barcodeInput).toHaveValue("");
  expect(optionWrites).toEqual([]);

  // Price is displayed as an untrusted string only, with no Use this action.
  await expect(page.getByText(/129\.9900 EUR/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Suggested price/i }),
  ).toHaveCount(0);

  await expectNoAxeViolations(page);

  // Keyboard activation of a single "Use this" fills only that field and never saves.
  const useManufacturer = page.getByRole("button", {
    name: "Use this for Manufacturer",
    exact: true,
  });
  await useManufacturer.focus();
  await expect(useManufacturer).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(manufacturerInput).toHaveValue("Suggested Brand");
  await expect(optionNameInput).toHaveValue(optionName);
  await expect(skuInput).toHaveValue("ORIG-1");
  await expect(barcodeInput).toHaveValue("");
  await expect(
    page.getByText(/Filled Manufacturer in this form/),
  ).toBeVisible();
  expect(optionWrites).toEqual([]);

  // 360px: suggestions and controls remain usable and axe-clean with no overflow.
  await page.setViewportSize({ width: 360, height: 740 });
  await expect(useManufacturer).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(1);
  await expectNoAxeViolations(page);

  // The user still saves explicitly through the existing option PATCH.
  const patchResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "PATCH" &&
      new URL(response.url()).pathname ===
        `/api/v1/projects/${projectId}/options/${optId}/`,
  );
  await page
    .getByRole("button", { name: "Save alternative", exact: true })
    .click();
  expect((await patchResponse).status()).toBe(200);
  await expect.poll(() => optionWrites.length).toBe(1);

  await page.reload();
  await expect(
    page.getByRole("heading", { name: optionName, exact: true }),
  ).toBeVisible();
  await expect(manufacturerInput).toHaveValue("Suggested Brand");
  await expect(skuInput).toHaveValue("ORIG-1");
});

test("phase 14: URL import UI is not exposed to external builder", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const projectName = `E2E Phase14 Builder ${stamp}`;
  const reqName = `E2E Import Builder Req ${stamp}`;
  const optionName = `E2E Import Builder Option ${stamp}`;
  const builderEmail = `url-builder-${stamp}@example.com`;
  const builderPassword = "builder-password-12345";

  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  await page.goto("/projects");
  await page.getByLabel("Project name").fill(projectName);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);

  await page.goto(`/projects/${projectId}/requirements`);
  await page.getByRole("button", { name: "Add item" }).click();
  await page.getByLabel("Renovation item").fill(reqName);
  await page.locator("#req-category").selectOption({ index: 1 });
  await page.getByLabel("Quantity").fill("1");
  await page.getByRole("button", { name: "Create item" }).click();
  await expect(page.getByRole("link", { name: reqName })).toBeVisible();
  await page.getByRole("link", { name: reqName }).click();
  await expect(page.getByRole("heading", { name: reqName })).toBeVisible();
  const reqId = page.url().match(/\/requirements\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(reqId).toHaveLength(36);

  await page.getByRole("button", { name: "Add alternative" }).click();
  await page.getByLabel("Alternative name", { exact: true }).fill(optionName);
  await page.getByRole("button", { name: "Create alternative" }).click();
  await expect(page.getByRole("link", { name: optionName })).toBeVisible();
  await page.getByLabel("Option", { exact: true }).selectOption({ index: 1 });
  await page.getByRole("button", { name: "Propose decision" }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve decision" })
    .click();
  await expect(page.getByText(/approved/).first()).toBeVisible();

  await clickMenuLink(page, "Members");
  await page.getByLabel("Email address").fill(builderEmail);
  await page.getByLabel("Role", { exact: true }).selectOption("builder");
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
  const builderImportRequests: string[] = [];
  builderPage.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (path.includes("/imports/")) builderImportRequests.push(path);
  });

  await builderPage.goto(invitePath);
  await expect(
    builderPage.getByRole("heading", { name: "Accept invitation" }),
  ).toBeVisible();
  await builderPage.getByLabel("Display name").fill("E2E Import Builder");
  await builderPage.getByLabel("Password").fill(builderPassword);
  await builderPage
    .getByRole("button", { name: "Accept invitation and create account" })
    .click();
  await expect(builderPage).toHaveURL(/\/login\/?\?next=/);
  await builderPage.getByLabel("Email").fill(builderEmail);
  await builderPage.getByLabel("Password").fill(builderPassword);
  await builderPage.getByRole("button", { name: "Sign in" }).click();
  await expect(builderPage).toHaveURL(
    new RegExp(`/projects/${projectId}/requirements/?$`),
  );

  await builderPage.goto(`/projects/${projectId}/requirements/${reqId}`);
  await expect(
    builderPage.getByRole("heading", { name: reqName }),
  ).toBeVisible();
  await expect(
    builderPage.getByRole("heading", { name: "Alternatives" }),
  ).toBeVisible();
  await expect(
    builderPage.getByRole("heading", { name: "Import from URL" }),
  ).toHaveCount(0);
  await expect(
    builderPage.getByRole("button", { name: "Import from URL" }),
  ).toHaveCount(0);
  await expect(
    builderPage.getByLabel("Product page URL for import"),
  ).toHaveCount(0);
  await expect(
    builderPage.getByRole("button", { name: "Add alternative" }),
  ).toHaveCount(0);
  await expect(
    builderPage.getByRole("button", { name: "Save alternative" }),
  ).toHaveCount(0);
  expect(builderImportRequests).toEqual([]);
  await expectNoAxeViolations(builderPage);

  await builderContext.close();
});
