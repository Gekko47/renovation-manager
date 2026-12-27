import type { RoomTypeValue } from "@/lib/ui/tone";
import { getRoomSwatch } from "@/lib/ui/tone";

import type { RoomItemGroup } from "./api";

export function roomTypeLabel(type: string | null | undefined): string {
  return getRoomSwatch((type ?? "other") as RoomTypeValue).label;
}

/** The colour that stands for this kind of room everywhere. */
export function roomSwatch(type: string | null | undefined): string {
  return getRoomSwatch((type ?? "other") as RoomTypeValue).className;
}

/** Still to choose; everything else has something chosen. */
export const isOpenGroup = (group: RoomItemGroup) =>
  group === "needs_decision" || group === "other";

/** What happens next, in this order; the server decides which group an item is in. */
export const STATUS_GROUPS: ReadonlyArray<{ value: RoomItemGroup; label: string }> = [
  { value: "needs_decision", label: "Ready to choose" },
  { value: "other", label: "Still looking" },
  { value: "to_buy", label: "To buy" },
  { value: "on_the_way", label: "On the way" },
  { value: "done", label: "Done" },
];
