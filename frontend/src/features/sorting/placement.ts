import type { Placement, SortGroup } from "./api";

/** What the user sees and can change before saving one product. */
export interface Choice {
  name: string;
  amount: string;
  currency: string;
  supplierId: string;
  /** Empty: decide later. */
  requirementId: string;
  /** Empty: a new alternative. */
  optionId: string;
  photos: SortGroup["photos"];
}

export function firstChoice(
  group: SortGroup,
  currency: string,
  supplierId = "",
): Choice {
  const place = group.places[0];
  return {
    name: group.values.name ?? "",
    amount: group.values.amount ?? "",
    currency: group.values.currency ?? currency,
    supplierId: group.supplier ?? supplierId,
    requirementId: place?.requirement ?? "",
    optionId: place?.option ?? "",
    photos: group.photos,
  };
}

const DETAILS = [
  "sku",
  "model_number",
  "barcode",
  "width",
  "height",
  "depth",
  "dimension_unit",
] as const;

export function toPlacement(group: SortGroup, choice: Choice): Placement {
  const details = Object.fromEntries(
    DETAILS.filter((key) => group.values[key]).map((key) => [key, group.values[key]]),
  );
  return {
    photos: choice.photos.map(({ photo, index }) => ({ photo, index })),
    ...(choice.optionId
      ? { option: choice.optionId }
      : { ...details, name: choice.name.trim(), requirement: choice.requirementId || null }),
    // The server keeps a price only together with the store that asked it.
    ...(choice.amount && choice.supplierId
      ? {
          amount: choice.amount,
          currency: choice.currency.toUpperCase(),
          supplier: choice.supplierId,
        }
      : {}),
  };
}
