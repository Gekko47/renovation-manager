import type { RoomTypeValue } from "@/lib/ui/tone";
import { getRoomSwatch } from "@/lib/ui/tone";

import type { RoomItemGroup } from "./api";

export function roomTypeLabel(type: string | null | undefined): string {
  return getRoomSwatch((type ?? "other") as RoomTypeValue).label;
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
