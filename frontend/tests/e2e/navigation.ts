import { expect, type Page } from "@playwright/test";

/**
 * U2 shell navigation helpers. Desktop (>=1024px) shows the persistent side
 * menu; below 1024px navigation lives in the "Open menu" drawer. Tests use
 * these helpers instead of the removed Project tools disclosure.
 */
const DESKTOP_MIN_WIDTH = 1024;

function isNarrow(page: Page): boolean {
  return (page.viewportSize()?.width ?? 1280) < DESKTOP_MIN_WIDTH;
}

export async function openMenu(page: Page): Promise<void> {
  if (!isNarrow(page)) return;
  const drawer = page.getByTestId("side-menu-drawer");
  if (await drawer.isVisible()) return;
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(drawer).toBeVisible();
}

function menuScope(page: Page) {
  return isNarrow(page)
    ? page.getByTestId("side-menu-drawer")
    : page.getByRole("complementary", { name: "Side menu" });
}

export async function clickMenuLink(page: Page, label: string): Promise<void> {
  await openMenu(page);
  await menuScope(page).getByRole("link", { name: label, exact: true }).click();
  if (isNarrow(page)) {
    await expect(page.getByTestId("side-menu-drawer")).toBeHidden();
  }
}

export async function openProjectSwitcher(page: Page): Promise<void> {
  await openMenu(page);
  await menuScope(page)
    .getByRole("button", { name: /project switcher/i })
    .click();
}

export async function openAccountMenu(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Account menu" }).click();
}

/**
 * Create a project through the three-step sheet and skip its first rooms.
 * Ends on the rooms screen and returns the project id. The currency is always
 * set, because its default follows the time zone of the machine.
 */
export async function createProject(
  page: Page,
  name: string,
  { currency = "GBP" }: { currency?: string } = {},
): Promise<string> {
  await page.goto("/projects?new=1");
  const sheet = page.getByRole("dialog", { name: "New project" });
  await sheet.getByLabel("Project name").fill(name);
  await sheet.getByRole("button", { name: "Next" }).click();
  await sheet.getByLabel("Currency").fill(currency);
  await sheet.getByRole("button", { name: "Create project" }).click();
  await sheet.getByRole("button", { name: "Skip for now" }).click();
  await expect(page).toHaveURL(/\/projects\/[0-9a-f-]{36}\/rooms\/?$/);
  const projectId = page.url().match(/\/projects\/([0-9a-f-]{36})/)?.[1] ?? "";
  expect(projectId).toHaveLength(36);
  return projectId;
}
