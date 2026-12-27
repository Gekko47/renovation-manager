#!/usr/bin/env node
// U1-T6 guardrail: fail on raw Tailwind colour classes outside the token layer
// (components/ui and globals.css).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

export const RAW_COLOR_PATTERN =
  /\b(?:neutral|emerald|stone|amber|red|green)-\d{2,3}\b/g;

// Empty since R5: every file uses the design tokens. Keep it empty.
export const DEFAULT_ALLOWLIST = [];

function walk(dir, files = []) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path, files);
    else if (/\.(tsx?|css)$/.test(name)) files.push(path);
  }
  return files;
}

function isExcluded(relativeToRoot) {
  const posix = relativeToRoot.split(sep).join("/");
  return (
    posix === "src/app/globals.css" ||
    posix.startsWith("src/components/ui/") ||
    posix === "src/lib/api/schema.d.ts"
  );
}

/**
 * Returns violations for raw colour classes in `rootDir/src`.
 * `allowlist` entries are paths relative to `rootDir`.
 */
export function checkUiTokens(
  rootDir,
  { allowlist = DEFAULT_ALLOWLIST } = {},
) {
  const allowed = new Set(allowlist);
  const violations = [];
  let scanned = 0;
  let allowlistedFiles = 0;

  for (const file of walk(join(rootDir, "src"))) {
    const relativePath = relative(rootDir, file);
    if (isExcluded(relativePath)) continue;
    scanned += 1;
    const text = readFileSync(file, "utf8");
    const matches = [...text.matchAll(RAW_COLOR_PATTERN)];
    if (matches.length === 0) continue;

    const posixPath = relativePath.split(sep).join("/");
    if (allowed.has(posixPath)) {
      allowlistedFiles += 1;
      continue;
    }
    for (const match of matches) {
      const line = text.slice(0, match.index ?? 0).split("\n").length;
      violations.push({ file: posixPath, line, token: match[0] });
    }
  }

  return { scanned, allowlistedFiles, violations };
}

function main() {
  const args = process.argv.slice(2);
  let rootDir = resolve(fileURLToPath(new URL("..", import.meta.url)));
  for (let index = 0; index < args.length; index += 1) {
    if (args[index] === "--root" && args[index + 1]) {
      rootDir = resolve(args[index + 1]);
      index += 1;
    }
  }
  const result = checkUiTokens(rootDir);
  if (result.violations.length > 0) {
    for (const violation of result.violations) {
      console.error(
        `${violation.file}:${violation.line}: raw colour class "${violation.token}" (use a semantic token)`,
      );
    }
    console.error(
      `check-ui-tokens: FAIL — ${result.violations.length} raw colour class(es) outside components/ui`,
    );
    process.exit(1);
  }
  console.log(
    `check-ui-tokens: OK — scanned ${result.scanned} file(s), ${result.allowlistedFiles} allowlisted (to shrink in U8)`,
  );
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main();
}
