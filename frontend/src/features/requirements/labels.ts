import type { RoomTypeValue } from "@/lib/ui/tone";
import { getRoomSwatch } from "@/lib/ui/tone";

import type { RoomItemGroup } from "./api";
import type { units } from "./schemas";

const UNIT_LABELS: Record<(typeof units)[number], string> = {
  each: "each",
  metre: "m",
  square_metre: "m²",
  cubic_metre: "m³",
  litre: "L",
  kilogram: "kg",
  hour: "hour",
  day: "day",
  set: "set",
  box: "box",
  pack: "pack",
  other: "unit",
};

export function unitLabel(unit: string | null | undefined): string {
  return UNIT_LABELS[(unit ?? "other") as keyof typeof UNIT_LABELS] ?? "unit";
}

export function roomTypeLabel(type: string | null | undefined): string {
  return getRoomSwatch((type ?? "other") as RoomTypeValue).label;
}

/** "12.000" reads as "12", "2.500" as "2.5". Text only, no arithmetic. */
export function plainQuantity(value: string): string {
  return value.includes(".") ? value.replace(/\.?0+$/, "") : value;
}

/** Room screen filters; the server decides which group an item is in. */
export const GROUP_FILTERS: ReadonlyArray<{
  value: "all" | Exclude<RoomItemGroup, "other">;
  label: string;
}> = [
  { value: "all", label: "All" },
  { value: "needs_decision", label: "Needs decision" },
  { value: "to_buy", label: "To buy" },
  { value: "on_the_way", label: "On the way" },
  { value: "done", label: "Done" },
];
