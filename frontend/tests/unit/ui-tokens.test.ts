import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

import {
  checkUiTokens,
  DEFAULT_ALLOWLIST,
} from "../../scripts/check-ui-tokens.mjs";

const tempDirs: string[] = [];

function fixture(files: Record<string, string>) {
  const root = mkdtempSync(join(tmpdir(), "ui-tokens-"));
  tempDirs.push(root);
  for (const [path, content] of Object.entries(files)) {
    const target = join(root, path);
    mkdirSync(join(target, ".."), { recursive: true });
    writeFileSync(target, content, "utf8");
  }
  return root;
}

afterEach(() => {
  while (tempDirs.length) {
    const dir = tempDirs.pop();
    if (dir) rmSync(dir, { recursive: true, force: true });
  }
});

describe("check-ui-tokens", () => {
  it("passes the repository tree with the U1 allowlist", () => {
    const result = checkUiTokens(process.cwd());
    expect(result.violations).toEqual([]);
    expect(result.scanned).toBeGreaterThan(0);
    expect(DEFAULT_ALLOWLIST.length).toBeGreaterThan(0);
  });

  it("fails on raw colour classes outside components/ui", () => {
    const root = fixture({
      "src/features/example/card.tsx": 'export const x = "bg-neutral-100 text-red-700";\n',
    });
    const result = checkUiTokens(root, { allowlist: [] });
    expect(result.violations).toEqual([
      { file: "src/features/example/card.tsx", line: 1, token: "neutral-100" },
      { file: "src/features/example/card.tsx", line: 1, token: "red-700" },
    ]);
  });

  it("allows raw colours in components/ui and globals.css", () => {
    const root = fixture({
      "src/components/ui/button.tsx": 'export const x = "bg-emerald-900";\n',
      "src/app/globals.css": ".x { color: red; }\n",
    });
    expect(checkUiTokens(root, { allowlist: [] }).violations).toEqual([]);
  });

  it("honours the explicit allowlist per file", () => {
    const root = fixture({
      "src/features/legacy/a.tsx": 'const x = "bg-amber-50";\n',
      "src/features/new/b.tsx": 'const y = "bg-stone-100";\n',
    });
    const result = checkUiTokens(root, {
      allowlist: ["src/features/legacy/a.tsx"],
    });
    expect(result.violations).toEqual([
      { file: "src/features/new/b.tsx", line: 1, token: "stone-100" },
    ]);
    expect(result.allowlistedFiles).toBe(1);
  });
});
