import { Fragment } from "react";

import { formatMoney } from "@/lib/money";
import { unitLabel } from "@/lib/quantity";

import type { RoomItem } from "../api";

/** What is chosen and what it costs, or how many alternatives there are. */
export function ItemLine({ item, currency }: { item: RoomItem; currency: string }) {
  if (item.chosen.length === 0) {
    return item.alternatives === 0
      ? "Nothing added yet"
      : `${item.alternatives} ${item.alternatives === 1 ? "alternative" : "alternatives"}`;
  }
  return item.chosen.map((option, index) => (
    <Fragment key={option.id}>
      {index > 0 ? "; " : ""}
      <span className="break-words">{option.name}</span>
      {option.converted_unit_price ? (
        <>
          ,{" "}
          <span className="numeric whitespace-nowrap font-semibold text-ink">
            {formatMoney(option.converted_unit_price)} {currency}
          </span>
          {item.unit === "each" ? null : ` / ${unitLabel(item.unit)}`}
        </>
      ) : option.unpriced ? (
        ", no price yet"
      ) : null}
    </Fragment>
  ));
}
