import type { ComboboxOption } from "@/components/ui/combobox";
import { TypeChip } from "@/components/ui/type-icon";
import type { Category, Room, RoomItem } from "@/features/requirements";
import { ITEM_KINDS, itemKind, usualKinds, type ItemKind } from "@/lib/ui/item-types";
import { getRoomSwatch, type RoomTypeValue } from "@/lib/ui/tone";
import { cn } from "@/lib/utils";

/** The items that never got a room; they can still get alternatives. */
export const NO_ROOM = "none";
/** Chosen as "type" for a photo of the room as it is. */
export const ROOM_ITSELF = "room";

const plural = (count: number, word: string) =>
  `${count} ${word}${count === 1 ? "" : "s"}`;

export function alternativesText(count: number): string {
  return count === 0 ? "Nothing added yet" : plural(count, "alternative");
}

export function roomOptions(rooms: Room[], withNoRoom: boolean): ComboboxOption[] {
  return [
    ...rooms.map((room) => ({
      value: room.id,
      label: room.name,
      icon: (
        <span
          aria-hidden="true"
          className={cn("h-9 w-9 shrink-0 rounded-field", swatchClass(room))}
        />
      ),
    })),
    ...(withNoRoom ? [{ value: NO_ROOM, label: "Items without a room" }] : []),
  ];
}

export function swatchClass(room: Room | undefined): string {
  return getRoomSwatch((room?.room_type ?? "other") as RoomTypeValue).className;
}

/**
 * The types that make sense in this room: first those that are there already,
 * then the usual ones. The rest only comes on request.
 */
export function typeOptions({
  room,
  items,
  categories,
  withPhoto,
  showAll,
}: {
  /** Missing for the items without a room. */
  room: Room | undefined;
  items: RoomItem[];
  categories: Category[];
  withPhoto: boolean;
  showAll: boolean;
}): { options: ComboboxOption[]; hidden: number } {
  const color = swatchClass(room);
  const chip = (kind: string | null | undefined) => (
    <TypeChip kind={kind} className={color} />
  );

  const present = new Map<string, RoomItem[]>();
  for (const item of items) {
    present.set(item.category, [...(present.get(item.category) ?? []), item]);
  }
  const already = [...present.values()].map((group): ComboboxOption => {
    const alternatives = group.reduce((sum, item) => sum + item.alternatives, 0);
    return {
      value: group[0].category,
      label: group[0].category_name,
      description: alternativesText(alternatives),
      icon: chip(group[0].category_kind),
      group: room ? `Already in ${room.name}` : "Already added",
    };
  });
  if (!room) return { options: already, hidden: 0 };

  const fitting = usualKinds(room.room_type);
  const order = fitting ?? (Object.keys(ITEM_KINDS) as ItemKind[]);
  const rank = (category: Category) => {
    const position = order.indexOf(itemKind(category.kind));
    return position < 0 ? order.length : position;
  };
  const absent = categories
    .filter((category) => !present.has(category.id))
    .sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name));
  const usual = absent.filter((category) => !fitting || rank(category) < order.length);
  const rest = absent.filter((category) => !usual.includes(category));
  const option = (category: Category, group: string): ComboboxOption => ({
    value: category.id,
    label: category.name,
    icon: chip(category.kind),
    group,
  });
  return {
    options: [
      ...already,
      ...usual.map((category) => option(category, `New for ${room.name}`)),
      ...(showAll ? rest.map((category) => option(category, "Other types")) : []),
      ...(withPhoto
        ? [{ value: ROOM_ITSELF, label: "The room itself", group: "Not for an item" }]
        : []),
    ],
    hidden: showAll ? 0 : rest.length,
  };
}
