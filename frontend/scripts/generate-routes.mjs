import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";

const root = resolve(process.argv[2] ?? ".");
const table = JSON.parse(readFileSync(resolve(root, "src/lib/route-table.json"), "utf8"));
const outDir = resolve(root, "out");

const routes = table.routes.map((route) => {
  const params = [...route.pattern.matchAll(/\{([A-Za-z_][A-Za-z0-9_]*)\}/g)].map((m) => m[1]);
  const templatePath = resolve(outDir, route.template);
  try {
    const content = readFileSync(templatePath, "utf8");
    if (!content.includes("<script")) {
      throw new Error(`route template has no script tags: ${route.template}`);
    }
  } catch (error) {
    throw new Error(`missing exported template for ${route.pattern}: ${route.template} (${error})`);
  }
  return { pattern: route.pattern, template: route.template, params };
});

const destination = resolve(outDir, "routes.json");
mkdirSync(dirname(destination), { recursive: true });
writeFileSync(destination, `${JSON.stringify({ version: 1, routes }, null, 2)}\n`);
console.log(`generate-routes: wrote ${routes.length} route(s) to out/routes.json`);
