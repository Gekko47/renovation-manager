import {
  Archive,
  Bath,
  BedDouble,
  Blinds,
  ChefHat,
  DoorOpen,
  Droplet,
  Droplets,
  Grid2x2,
  Grid3x3,
  Heater,
  LampCeiling,
  Layers,
  PaintRoller,
  Plug,
  RectangleHorizontal,
  Refrigerator,
  Shapes,
  ShowerHead,
  Sofa,
  Toilet,
  Trees,
  Wallpaper,
  type LucideIcon,
} from "lucide-react";

import type { components } from "@/lib/api/schema";

import type { RoomTypeValue } from "./tone";

export type ItemKind = components["schemas"]["CategoryKindEnum"];

/** One icon per type, the same everywhere: tiles, rows, photos and the type list. */
export const ITEM_KINDS: Record<ItemKind, { label: string; icon: LucideIcon }> = {
  flooring: { label: "Flooring", icon: Layers },
  tiles: { label: "Tiles", icon: Grid3x3 },
  paint: { label: "Paint", icon: PaintRoller },
  wallpaper: { label: "Wallpaper", icon: Wallpaper },
  lighting: { label: "Lighting", icon: LampCeiling },
  sockets: { label: "Sockets and switches", icon: Plug },
  heating: { label: "Heating", icon: Heater },
  doors: { label: "Doors", icon: DoorOpen },
  windows: { label: "Windows", icon: Grid2x2 },
  curtains: { label: "Curtains and blinds", icon: Blinds },
  units: { label: "Kitchen units", icon: ChefHat },
  worktop: { label: "Worktop", icon: RectangleHorizontal },
  sink: { label: "Sink and tap", icon: Droplets },
  appliance: { label: "Appliances", icon: Refrigerator },
  bath: { label: "Bath", icon: Bath },
  shower: { label: "Shower", icon: ShowerHead },
  toilet: { label: "Toilet", icon: Toilet },
  basin: { label: "Basin and tap", icon: Droplet },
  bed: { label: "Bed", icon: BedDouble },
  sofa: { label: "Sofa and chairs", icon: Sofa },
  storage: { label: "Storage", icon: Archive },
  garden: { label: "Garden", icon: Trees },
  other: { label: "Other", icon: Shapes },
};

const COMMON: ItemKind[] = [
  "flooring",
  "paint",
  "lighting",
  "sockets",
  "heating",
  "doors",
  "windows",
];

/** What people usually choose for a room; the first ones are offered first. */
const USUAL: Partial<Record<RoomTypeValue, ItemKind[]>> = {
  kitchen: ["units", "worktop", "sink", "appliance", "tiles", ...COMMON],
  bathroom: ["tiles", "shower", "bath", "toilet", "basin", "storage", ...COMMON],
  bedroom: ["bed", "storage", "curtains", "wallpaper", ...COMMON],
  living_room: ["sofa", "curtains", "storage", "wallpaper", ...COMMON],
  dining_room: ["sofa", "curtains", "storage", "wallpaper", ...COMMON],
  hallway: ["storage", "wallpaper", ...COMMON],
  utility: ["units", "worktop", "sink", "appliance", "storage", "tiles", ...COMMON],
  office: ["storage", "curtains", "wallpaper", ...COMMON],
  garage: ["storage", ...COMMON],
  loft: ["storage", "curtains", ...COMMON],
  basement: ["storage", "appliance", ...COMMON],
  external: ["garden", "lighting", "paint", "doors", "windows", "sockets"],
};

/** The usual types for a room, or null when every type may be expected there. */
export function usualKinds(roomType: string | null | undefined): ItemKind[] | null {
  return USUAL[roomType as RoomTypeValue] ?? null;
}

export function itemKind(kind: string | null | undefined): ItemKind {
  return kind && kind in ITEM_KINDS ? (kind as ItemKind) : "other";
}
