import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// U1-T6 contrast gate: parses the actual @theme tokens from globals.css so
// drift in the palette fails rather than passing against copied values.

const css = readFileSync(join(process.cwd(), "src/app/globals.css"), "utf8");

function tokenHex(name: string): string {
  const match = new RegExp(`--color-${name}:\\s*(#[0-9a-fA-F]{6})\\s*;`).exec(
    css,
  );
  if (!match) throw new Error(`Missing --color-${name} token in globals.css`);
  return match[1];
}

function luminance(hex: string): number {
  const channels = [1, 3, 5].map((start) =>
    parseInt(hex.slice(start, start + 2), 16) / 255,
  );
  const [r, g, b] = channels.map((value) =>
    value <= 0.03928
      ? value / 12.92
      : ((value + 0.055) / 1.055) ** 2.4,
  );
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(foreground: string, background: string): number {
  const a = luminance(foreground);
  const b = luminance(background);
  const light = Math.max(a, b);
  const dark = Math.min(a, b);
  return (light + 0.05) / (dark + 0.05);
}

const PAIRS: Array<[string, string, number]> = [
  ["ink", "plaster", 4.5],
  ["ink", "surface", 4.5],
  ["slate", "plaster", 4.5],
  ["slate", "surface", 4.5],
  ["blueprint", "surface", 4.5],
  ["blueprint", "plaster", 4.5],
  ["blueprint", "blueprint-tint", 4.5],
  ["surface", "blueprint", 4.5],
  ["surface", "blueprint-hover", 4.5],
  ["ink", "tape", 4.5],
  ["ink", "tape-hover", 4.5],
  ["sage", "surface", 4.5],
  ["sage", "sage-tint", 4.5],
  ["rust", "surface", 4.5],
  ["rust", "rust-tint", 4.5],
  ["danger", "surface", 4.5],
  ["danger", "danger-tint", 4.5],
  ["edge", "surface", 3],
  ["edge", "plaster", 3],
  ["ink", "swatch-sage", 4.5],
  ["ink", "swatch-mist", 4.5],
  ["ink", "swatch-lilac", 4.5],
  ["ink", "swatch-oat", 4.5],
  ["ink", "swatch-rose", 4.5],
  ["ink", "swatch-slate", 4.5],
  ["ink", "swatch-moss", 4.5],
  ["ink", "swatch-chalk", 4.5],
];

describe("design token contrast (UX_GUIDE §2.1/METRICS)", () => {
  it.each(PAIRS)(
    "%s on %s meets WCAG %.1f:1",
    (foreground, background, minimum) => {
      const ratio = contrast(tokenHex(foreground), tokenHex(background));
      expect(ratio).toBeGreaterThanOrEqual(minimum);
    },
  );

  it("tape is reserved as a fill: ink on tape meets 4.5:1", () => {
    expect(contrast(tokenHex("ink"), tokenHex("tape"))).toBeGreaterThanOrEqual(
      4.5,
    );
  });
});
