import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import ts from "typescript";
import { describe, expect, it } from "vitest";

/**
 * Goal W1 in docs/plans/room-first-goals.md: the interface says room, item, type,
 * alternative, photo and store. These are the older words for the same things.
 */
const OLD =
  /\b(products?|candidates?|requirements?|categor(y|ies)|suppliers?|renovation (items?|types?))\b/i;

const ALLOWED = new Set([
  // Goal A7 names these two answers.
  "One product",
  "Different products",
  // About a password, not about an item.
  "Password does not meet the requirements.",
]);

function files(folder: string): string[] {
  return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const path = join(folder, entry.name);
    if (entry.isDirectory()) return files(path);
    return /\.tsx?$/.test(path) && !path.endsWith(".d.ts") ? [path] : [];
  });
}

/** Text a person can read: JSX text, and strings that are a sentence or a capitalised word. */
function oldWords(name: string, code: string): string[] {
  const source = ts.createSourceFile(name, code, ts.ScriptTarget.Latest, true);
  const found: string[] = [];
  const visit = (node: ts.Node) => {
    let text: string | null = null;
    if (ts.isJsxText(node)) text = node.text.replace(/\s+/g, " ").trim();
    else if (
      (ts.isStringLiteralLike(node) ||
        ts.isTemplateHead(node) ||
        ts.isTemplateMiddle(node) ||
        ts.isTemplateTail(node)) &&
      !ts.isImportDeclaration(node.parent) &&
      // Names of API types are code: Schemas["Supplier"].
      !ts.isLiteralTypeNode(node.parent) &&
      (/\s/.test(node.text.trim()) || /^[A-Z]/.test(node.text)) &&
      !node.text.startsWith("/")
    )
      text = node.text.trim();
    if (text && OLD.test(text) && !ALLOWED.has(text)) found.push(`${name}: ${text}`);
    ts.forEachChild(node, visit);
  };
  visit(source);
  return found;
}

describe("words in the interface", () => {
  it("finds an old word in text, in attributes and in templates", () => {
    const code =
      'const a = <p title="Add product">New candidate {b}</p>; const c = `Supplier ${b}`; const d = "category";';
    expect(oldWords("a.tsx", code)).toHaveLength(3);
  });

  it("uses none of the old words", () => {
    expect(
      files("src").flatMap((path) => oldWords(path, readFileSync(path, "utf8"))),
    ).toEqual([]);
  });
});
