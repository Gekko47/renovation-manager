import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

// U1-T7: route-less design gallery screenshot + axe gate. The gallery is only
// rendered in e2e builds (NEXT_PUBLIC_DESIGN_GALLERY=1) at the existing `/`
// path with `?design-gallery=1`; no production route was added.
const OUT_DIR = join(process.cwd(), "test-results", "design-gallery");

function formatViolations(
  violations: Awaited<ReturnType<AxeBuilder["analyze"]>>["violations"],
): string {
  return violations
    .map(
      (violation) =>
        `${violation.id} (${violation.impact ?? "unknown"}): ${violation.nodes
          .map((node) => node.target.join(" "))
          .join(", ")}`,
    )
    .join("\n");
}

test.describe("U1 design gallery", () => {
  test("renders the accepted visual system, passes axe at desktop/360 and saves screenshots", async ({
    page,
  }) => {
    mkdirSync(OUT_DIR, { recursive: true });

    for (const viewport of [
      { name: "desktop", width: 1440, height: 900 },
      { name: "mobile", width: 360, height: 740 },
    ]) {
      await page.setViewportSize({
        width: viewport.width,
        height: viewport.height,
      });
      await page.goto("/?design-gallery=1");
      await expect(
        page.getByRole("heading", { level: 1, name: "Design gallery" }),
      ).toBeVisible();
      await expect(
        page.getByRole("heading", { name: "Typography" }),
      ).toBeVisible();
      await expect(page.getByText("Waiting for a decision").first()).toBeVisible();

      const overflow = await page.evaluate(() => ({
        scrollWidth: Math.max(
          document.documentElement.scrollWidth,
          document.body ? document.body.scrollWidth : 0,
        ),
        clientWidth: document.documentElement.clientWidth,
      }));
      expect(
        overflow.scrollWidth,
        `${viewport.name} horizontal overflow: ${overflow.scrollWidth} > ${overflow.clientWidth}`,
      ).toBeLessThanOrEqual(overflow.clientWidth + 1);

      const results = await new AxeBuilder({ page }).analyze();
      expect(
        results.violations,
        `${viewport.name} axe violations:\n${formatViolations(results.violations)}`,
      ).toEqual([]);

      await page.screenshot({
        path: join(OUT_DIR, `gallery-${viewport.width}x${viewport.height}.png`),
        fullPage: true,
      });
    }
  });

  test("gallery overlays are keyboard operable and axe clean when open", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/?design-gallery=1");
    await expect(
      page.getByRole("heading", { level: 1, name: "Design gallery" }),
    ).toBeVisible();

    const dialogTrigger = page.getByRole("button", {
      name: "Open dialog example",
    });
    await dialogTrigger.click();
    const dialog = page.getByRole("dialog", {
      name: "Revoke this member's access?",
    });
    await expect(dialog).toBeVisible();
    const dialogAxe = await new AxeBuilder({ page }).analyze();
    expect(
      dialogAxe.violations,
      `open dialog axe violations:\n${formatViolations(dialogAxe.violations)}`,
    ).toEqual([]);
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(dialogTrigger).toBeFocused();

    const sheetTrigger = page.getByRole("button", {
      name: "Open sheet example",
    });
    await sheetTrigger.click();
    await expect(page.getByRole("dialog", { name: "Add room" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog", { name: "Add room" })).toBeHidden();
    await expect(sheetTrigger).toBeFocused();
  });
});
