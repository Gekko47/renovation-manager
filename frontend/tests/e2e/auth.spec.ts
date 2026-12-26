import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { createHmac } from "node:crypto";

const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-12345";

function base32Decode(input: string): Buffer {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const clean = input.toUpperCase().replace(/=+$/, "");
  let bits = 0;
  let value = 0;
  const bytes: number[] = [];
  for (const ch of clean) {
    const idx = alphabet.indexOf(ch);
    if (idx === -1) continue;
    value = (value << 5) | idx;
    bits += 5;
    if (bits >= 8) {
      bytes.push((value >>> (bits - 8)) & 0xff);
      bits -= 8;
    }
  }
  return Buffer.from(bytes);
}

function totp(secretBase32: string, offsetSteps = 0): string {
  const key = base32Decode(secretBase32);
  const counter = Math.floor(Date.now() / 1000 / 30) + offsetSteps;
  const buf = Buffer.alloc(8);
  buf.writeBigUInt64BE(BigInt(counter));
  const hash = createHmac("sha1", key).update(buf).digest();
  const offset = hash[hash.length - 1] & 0x0f;
  const code =
    (((hash[offset] & 0x7f) << 24) |
      ((hash[offset + 1] & 0xff) << 16) |
      ((hash[offset + 2] & 0xff) << 8) |
      (hash[offset + 3] & 0xff)) %
    1_000_000;
  return String(code).padStart(6, "0");
}

async function signIn(page: import("@playwright/test").Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("auth journey: sign in, enable MFA, sign out, sign in with MFA, sign out everywhere", async ({
  page,
}) => {
  await signIn(page);
  await expect(page).toHaveURL(/\/projects/);
  await page.goto("/account");
  await expect(page.getByText(EMAIL)).toBeVisible();

  // The account header names the user; each tab must pass axe.
  for (const tab of ["Sessions", "Preferences", "Security"]) {
    await page.getByRole("tab", { name: tab }).click();
    const axeTab = await new AxeBuilder({ page }).analyze();
    expect(axeTab.violations).toEqual([]);
  }
  const axeAccount = await new AxeBuilder({ page }).analyze();
  expect(axeAccount.violations).toEqual([]);

  // Enable MFA.
  await page.getByRole("button", { name: "Set up authenticator app" }).click();
  const secret =
    (await page.getByTestId("mfa-secret").textContent())?.trim() ?? "";
  expect(secret.length).toBeGreaterThan(10);
  await page.getByLabel("Code from your app").fill(totp(secret));
  await page.getByRole("button", { name: "Confirm and enable" }).click();
  await expect(page.getByTestId("recovery-codes")).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(
    page.getByText("Two-factor authentication", { exact: false }).first(),
  ).toBeVisible();

  // Sign out and sign back in (MFA step). Scope to the page card because the
  // app shell sidebar also offers Sign out.
  await page.getByRole("tab", { name: "Sessions" }).click();
  await page
    .locator("#main-content")
    .getByRole("button", { name: "Sign out", exact: true })
    .click();
  await expect(page).toHaveURL(/\/login/);
  await signIn(page);
  await expect(page).toHaveURL(/\/mfa/);
  await page.getByLabel("Code").fill(totp(secret, 1));
  await page.getByRole("button", { name: "Verify" }).click();
  await expect(page).toHaveURL(/\/projects/);

  // Sign out everywhere (account page).
  await page.goto("/account");
  await page.getByRole("tab", { name: "Sessions" }).click();
  await page.getByRole("button", { name: "Sign out everywhere" }).click();
  await page.getByRole("button", { name: "Sign out all devices" }).click();
  await expect(page).toHaveURL(/\/login/);
});

test("axe: login page has no violations", async ({ page }) => {
  await page.goto("/login");
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
});

test("second context is denied the account page", async ({ browser }) => {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto("/account");
  await expect(page).toHaveURL(/\/login/);
  await context.close();
});
