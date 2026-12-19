import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import {
  OPTION_STATUS_TONES,
  OPTION_STATUS_VALUES,
  REQUIREMENT_STATUS_TONES,
  REQUIREMENT_STATUS_VALUES,
  ROOM_TYPE_SWATCHES,
  ROOM_TYPE_VALUES,
  getOptionTone,
  getRequirementTone,
  getRoomSwatch,
} from "@/lib/ui/tone";

function backendEnum(relativePath: string, className: string): string[] {
  const source = readFileSync(join(process.cwd(), "..", relativePath), "utf8");
  const start = source.indexOf(`class ${className}(models.TextChoices):`);
  expect(start, `${className} in ${relativePath}`).toBeGreaterThanOrEqual(0);
  const remainder = source.slice(start + 1);
  const nextClass = remainder.search(/\nclass /);
  const block = nextClass >= 0 ? remainder.slice(0, nextClass) : remainder;
  const values = [...block.matchAll(/^\s+[A-Z][A-Z0-9_]*\s*=\s*"([^"]+)"/gm)].map(
    (match) => match[1],
  );
  expect(values.length, `${className} values`).toBeGreaterThan(0);
  return values;
}

describe("U1 tone and swatch maps", () => {
  it("maps every backend RequirementStatus value", () => {
    const backend = backendEnum("backend/apps/requirements/models.py", "RequirementStatus");
    expect([...REQUIREMENT_STATUS_VALUES].sort()).toEqual([...backend].sort());
    for (const status of backend) {
      const entry = REQUIREMENT_STATUS_TONES[status as keyof typeof REQUIREMENT_STATUS_TONES];
      expect(entry, status).toBeTruthy();
      expect(entry.label.length).toBeGreaterThan(0);
      expect(entry.className.length).toBeGreaterThan(0);
      expect(entry.icon.length).toBeGreaterThan(0);
    }
  });

  it("maps every backend OptionStatus value", () => {
    const backend = backendEnum("backend/apps/products/models.py", "OptionStatus");
    expect([...OPTION_STATUS_VALUES].sort()).toEqual([...backend].sort());
    for (const status of backend) {
      const entry = OPTION_STATUS_TONES[status as keyof typeof OPTION_STATUS_TONES];
      expect(entry, status).toBeTruthy();
      expect(entry.className.length).toBeGreaterThan(0);
    }
  });

  it("maps every backend RoomType value to a swatch", () => {
    const backend = backendEnum("backend/apps/requirements/models.py", "RoomType");
    expect([...ROOM_TYPE_VALUES].sort()).toEqual([...backend].sort());
    for (const roomType of backend) {
      const swatch = ROOM_TYPE_SWATCHES[roomType as keyof typeof ROOM_TYPE_SWATCHES];
      expect(swatch, roomType).toBeTruthy();
      expect(swatch.hex).toMatch(/^#[0-9A-F]{6}$/);
      expect(swatch.className.startsWith("bg-swatch-")).toBe(true);
    }
  });

  it("follows the UX_GUIDE status tone mapping", () => {
    expect(getRequirementTone("to_research").tone).toBe("quiet");
    expect(getRequirementTone("awaiting_decision").tone).toBe("attention");
    expect(getRequirementTone("approved").tone).toBe("decided");
    expect(getRequirementTone("ready_to_purchase").tone).toBe("decided");
    expect(getRequirementTone("ordered").tone).toBe("delivery");
    expect(getRequirementTone("partially_delivered").tone).toBe("delivery");
    expect(getRequirementTone("delivered").tone).toBe("done");
    expect(getRequirementTone("installed").tone).toBe("done");
    expect(getRequirementTone("on_hold").tone).toBe("paused");
    expect(getRequirementTone("on_hold").icon).toBe("pause");
    expect(getRequirementTone("cancelled").tone).toBe("cancelled");
    expect(getOptionTone("candidate").tone).toBe("quiet");
    expect(getOptionTone("shortlisted").tone).toBe("comparing");
    expect(getOptionTone("approved").tone).toBe("decided");
    expect(getOptionTone("rejected").tone).toBe("cancelled");
  });

  it("derives room swatches from the documented room types", () => {
    expect(getRoomSwatch("kitchen").hex).toBe("#CFE0D3");
    expect(getRoomSwatch("bathroom").hex).toBe("#D4E1EA");
    expect(getRoomSwatch("hallway").hex).toBe("#C9D3DA");
    expect(getRoomSwatch("garage").hex).toBe("#C9D3DA");
    expect(getRoomSwatch("office").hex).toBe("#C6D8C2");
    expect(getRoomSwatch("loft").hex).toBe("#C6D8C2");
    expect(getRoomSwatch("whole_house").hex).toBe("#E9EDEA");
  });
});
