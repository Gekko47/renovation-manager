#!/usr/bin/env node
// U1-T6 guardrail: fail on raw Tailwind colour classes outside the token layer
// (components/ui and globals.css). The allowlist covers pre-U8 feature files and
// shrinks to empty in U8, then the script should be called with no allowlist.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

export const RAW_COLOR_PATTERN =
  /\b(?:neutral|emerald|stone|amber|red|green)-\d{2,3}\b/g;

// Existing files to migrate in U8. Do not add new files here.
export const DEFAULT_ALLOWLIST = [
  "src/app/account/page.tsx",
  "src/app/login/page.tsx",
  "src/app/projects/[id]/members/page.tsx",
  "src/app/projects/[id]/page.tsx",
  "src/app/projects/page.tsx",
  "src/app/reset-password/confirm/page.tsx",
  "src/app/reset-password/page.tsx",
  "src/components/change-password-form.tsx",
  "src/components/login-form.tsx",
  "src/components/mfa-form.tsx",
  "src/features/budgets/components/budget.tsx",
  "src/features/comments/components/comments.tsx",
  "src/features/decisions/components/decisions.tsx",
  "src/features/imports/components/url-import.tsx",
  "src/features/media/components/asset-uploader.tsx",
  "src/features/media/components/files-library.tsx",
  "src/features/media/components/photo-gallery.tsx",
  "src/features/products/components/barcode-scanner.tsx",
  "src/features/products/components/capture.tsx",
  "src/features/products/components/comparison.tsx",
  "src/features/products/components/products.tsx",
  "src/features/projects/components/accept-invitation-form.tsx",
  "src/features/projects/components/audit-event-list.tsx",
  "src/features/projects/components/change-member-form.tsx",
  "src/features/projects/components/confirm-dialog.tsx",
  "src/features/projects/components/create-project-form.tsx",
  "src/features/projects/components/invite-form.tsx",
  "src/features/projects/components/members-table.tsx",
  "src/features/projects/components/project-settings-form.tsx",
  "src/features/projects/components/project-shell.tsx",
  "src/features/projects/components/projects-list.tsx",
  "src/features/projects/components/states.tsx",
  "src/features/purchasing/components/orders.tsx",
  "src/features/requirements/components/categories-manager.tsx",
  "src/features/requirements/components/dashboard-summary.tsx",
  "src/features/requirements/components/requirements.tsx",
  "src/features/requirements/components/rooms.tsx",
  "src/features/schedules/components/schedules.tsx",
  "src/features/suppliers/components/suppliers.tsx",
  "src/features/visits/components/visits.tsx",
];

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
