import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { ITEM_KINDS } from "@/lib/ui/item-types";

/** Goal F3 in docs/plans/room-first-goals.md. */
describe("icons of the item types", () => {
  it("gives every type of the API its own icon and label", () => {
    const schema = readFileSync("src/lib/api/schema.d.ts", "utf8");
    const values = /CategoryKindEnum: ([^;]+);/.exec(schema)?.[1].match(/\w+/g) ?? [];
    expect(values.length).toBeGreaterThan(20);
    expect(Object.keys(ITEM_KINDS).sort()).toEqual([...values].sort());

    const entries = Object.values(ITEM_KINDS);
    expect(new Set(entries.map((entry) => entry.icon)).size).toBe(entries.length);
    expect(new Set(entries.map((entry) => entry.label)).size).toBe(entries.length);
  });
});
