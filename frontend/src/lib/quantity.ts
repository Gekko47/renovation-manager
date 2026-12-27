const UNIT_LABELS: Record<string, string> = {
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
  return UNIT_LABELS[unit ?? "other"] ?? "unit";
}

/** "12.000" reads as "12", "2.500" as "2.5". Text only, no arithmetic. */
export function plainQuantity(value: string): string {
  return value.includes(".") ? value.replace(/\.?0+$/, "") : value;
}
