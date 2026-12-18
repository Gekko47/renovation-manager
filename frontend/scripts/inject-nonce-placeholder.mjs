import { readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";

const PLACEHOLDER = "__CSP_NONCE__";
const root = resolve(process.argv[2] ?? "out");

function htmlFiles(dir) {
  const files = [];
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) files.push(...htmlFiles(path));
    else if (path.endsWith(".html")) files.push(path);
  }
  return files;
}

let files = 0;
let tagged = 0;
for (const file of htmlFiles(root)) {
  const html = readFileSync(file, "utf8");
  let count = 0;
  const next = html.replace(/<(script|link)\b([^>]*)>/g, (match, tag, attrs) => {
    const isScript = tag === "script";
    const isScriptPreload =
      tag === "link" && /\brel=["']?preload/i.test(attrs) && /\bas=["']?script/i.test(attrs);
    if (!isScript && !isScriptPreload) return match;
    if (/\bnonce\s*=/.test(attrs)) return match;
    count += 1;
    return `<${tag} nonce="${PLACEHOLDER}"${attrs}>`;
  });
  const hasUnnoncedScript = [...next.matchAll(/<script\b[^>]*>/g)].some(
    (match) => !match[0].includes(`nonce="${PLACEHOLDER}"`),
  );
  if (hasUnnoncedScript) {
    throw new Error(`exported HTML has a script without the CSP nonce placeholder: ${file}`);
  }
  const scriptPreloadLinks = [...next.matchAll(/<link\b[^>]*>/g)]
    .map((match) => match[0])
    .filter((tag) => /\brel=["']?preload/i.test(tag) && /\bas=["']?script/i.test(tag));
  if (scriptPreloadLinks.some((tag) => !tag.includes(`nonce="${PLACEHOLDER}"`))) {
    throw new Error(
      `exported HTML has a script preload link without the CSP nonce placeholder: ${file}`,
    );
  }
  if (count > 0) {
    writeFileSync(file, next);
    files += 1;
    tagged += count;
  }
}
if (files === 0 && tagged === 0) {
  throw new Error(`no exported HTML files found under ${root}`);
}
console.log(`inject-nonce-placeholder: ${files} html file(s), ${tagged} tagged element(s)`);
