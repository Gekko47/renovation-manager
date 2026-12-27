import { formatDecimalString } from "@/lib/money";

import type { availabilities, priceSources, SpecificationEntry } from "./schemas";

export function taxBasisLabel(basis: string | null | undefined): string {
  return basis === "exclusive" ? "ex. tax" : "inc. tax";
}

export const AVAILABILITY_LABELS: Record<(typeof availabilities)[number], string> = {
  unknown: "Not known",
  in_stock: "In stock",
  to_order: "To order",
  discontinued: "Discontinued",
};

export const PRICE_SOURCE_LABELS: Record<(typeof priceSources)[number], string> = {
  manual: "Entered by hand",
  quote: "Quote",
  website: "Website",
  in_store: "In the store",
  other: "Other",
};

export function asSpecifications(value: unknown): SpecificationEntry[] {
  if (!Array.isArray(value)) return [];
  return value.filter(
    (entry): entry is SpecificationEntry =>
      typeof entry === "object" && entry !== null && "name" in entry && "value" in entry,
  );
}

const plain = (value: string) =>
  formatDecimalString(value, 3).replace(/\.?0+$/, "");

/** "600 wide, 38 deep, in mm"; null when no size is known. */
export function sizeText(product: {
  width?: string | null;
  height?: string | null;
  depth?: string | null;
  dimension_unit?: string;
}): string | null {
  const sizes = [
    product.width && `${plain(product.width)} wide`,
    product.height && `${plain(product.height)} high`,
    product.depth && `${plain(product.depth)} deep`,
  ].filter(Boolean);
  return sizes.length > 0 ? `${sizes.join(", ")} (${product.dimension_unit ?? "mm"})` : null;
}
