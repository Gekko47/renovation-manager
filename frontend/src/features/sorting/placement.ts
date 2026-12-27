import type { Category } from "@/features/requirements";

import type { Placement, SortGroup } from "./api";

/** What the user sees and can change before saving one alternative. */
export interface Choice {
  name: string;
  amount: string;
  currency: string;
  supplierId: string;
  /** With a type: a new item in this room, when no item is chosen. */
  roomId: string;
  categoryId: string;
  /** An existing item; empty for a new one. */
  requirementId: string;
  /** Empty: a new alternative. */
  optionId: string;
  photos: SortGroup["photos"];
}

export function firstChoice(
  group: SortGroup,
  currency: string,
  supplierId = "",
  categories: Category[] = [],
): Choice {
  const place = group.places[0];
  // Nothing in the room fits, but the label says what it is.
  const type = place
    ? undefined
    : categories.find(({ kind }) => group.category_kind && kind === group.category_kind);
  return {
    name: group.values.name ?? "",
    amount: group.values.amount ?? "",
    currency: group.values.currency ?? currency,
    supplierId: group.supplier ?? supplierId,
    roomId: group.room ?? "",
    categoryId: group.room ? (type?.id ?? "") : "",
    requirementId: place?.requirement ?? "",
    optionId: place?.option ?? "",
    photos: group.photos,
  };
}

export function hasPlace(choice: Choice): boolean {
  return Boolean(
    choice.optionId || choice.requirementId || (choice.roomId && choice.categoryId),
  );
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

function target(choice: Choice): Partial<Placement> {
  if (choice.optionId) return { option: choice.optionId };
  if (choice.requirementId) return { requirement: choice.requirementId };
  return { room: choice.roomId, category: choice.categoryId };
}

export function toPlacement(group: SortGroup, choice: Choice): Placement {
  const details = Object.fromEntries(
    DETAILS.filter((key) => group.values[key]).map((key) => [key, group.values[key]]),
  );
  return {
    photos: choice.photos.map(({ photo, index }) => ({ photo, index })),
    ...target(choice),
    ...(choice.optionId ? {} : { ...details, name: choice.name.trim() }),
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
