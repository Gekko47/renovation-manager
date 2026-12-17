import type { Page } from "@playwright/test";

export async function openProjectTools(page: Page): Promise<void> {
  const nav = page.getByRole("navigation", { name: "Project" });
  const details = nav.locator("details").first();
  const isOpen = await details.evaluate((element) =>
    (element as HTMLDetailsElement).open,
  );
  if (!isOpen) await details.locator("summary").click();
}

export async function clickProjectTool(
  page: Page,
  label: string,
): Promise<void> {
  await openProjectTools(page);
  await page
    .getByRole("navigation", { name: "Project" })
    .getByRole("link", { name: label, exact: true })
    .click();
}
