import {
  cpSync,
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { dirname, join, relative, resolve } from "node:path";

const PLACEHOLDER = "__CSP_NONCE__";
const frontendRoot = resolve(process.argv[2] ?? ".");
const outDir = resolve(frontendRoot, "out");
const distDir = resolve(frontendRoot, ".dist");

if (!existsSync(outDir)) {
  throw new Error("prepare-dist: frontend/out is missing; run next build first");
}
rmSync(distDir, { recursive: true, force: true });
for (const dir of ["static", "templates", "rsc"]) {
  mkdirSync(join(distDir, dir), { recursive: true });
}

let staticCount = 0;
let templateCount = 0;
let rscCount = 0;

function walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) {
      walk(path);
    } else {
      const rel = relative(outDir, path);
      if (rel === "routes.json") {
        cpSync(path, join(distDir, "routes.json"));
      } else if (rel.endsWith(".html")) {
        const html = readFileSync(path, "utf8");
        if (![...html.matchAll(/<script\b[^>]*>/g)].every((m) => m[0].includes(`nonce="${PLACEHOLDER}"`))) {
          throw new Error(`prepare-dist: HTML template lacks CSP nonce placeholder: ${rel}`);
        }
        const destination = join(distDir, "templates", rel);
        mkdirSync(dirname(destination), { recursive: true });
        cpSync(path, destination);
        templateCount += 1;
      } else if (rel.endsWith(".txt")) {
        const destination = join(distDir, "rsc", rel);
        mkdirSync(dirname(destination), { recursive: true });
        cpSync(path, destination);
        rscCount += 1;
      } else {
        const destination = join(distDir, "static", rel);
        mkdirSync(dirname(destination), { recursive: true });
        cpSync(path, destination);
        staticCount += 1;
      }
    }
  }
}

walk(outDir);

if (staticCount === 0 || templateCount === 0 || rscCount === 0) {
  throw new Error(
    `prepare-dist: incomplete build (static=${staticCount}, templates=${templateCount}, rsc=${rscCount})`,
  );
}
if (!existsSync(join(distDir, "routes.json"))) {
  throw new Error("prepare-dist: out/routes.json missing; run generate-routes.mjs first");
}
writeFileSync(
  join(distDir, "BUILD-INFO.json"),
  `${JSON.stringify({ routes: "routes.json", templates: templateCount, rsc: rscCount }, null, 2)}\n`,
);
console.log(
  `prepare-dist: static=${staticCount} templates=${templateCount} rsc=${rscCount} -> ${distDir}`,
);
