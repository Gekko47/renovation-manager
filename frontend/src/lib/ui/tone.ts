// U1-T5: single client-side tone map for backend enums.
// No backend field is added for tones/swatches; tests iterate the backend
// TextChoices values so a missing enum member fails.

export const REQUIREMENT_STATUS_VALUES = [
  "to_research",
  "researching",
  "options_available",
  "shortlisted",
  "awaiting_decision",
  "approved",
  "ready_to_purchase",
  "ordered",
  "partially_delivered",
  "delivered",
  "installed",
  "on_hold",
  "cancelled",
] as const;

export type RequirementStatusValue = (typeof REQUIREMENT_STATUS_VALUES)[number];

export const OPTION_STATUS_VALUES = [
  "candidate",
  "shortlisted",
  "approved",
  "rejected",
] as const;

export type OptionStatusValue = (typeof OPTION_STATUS_VALUES)[number];

export const ROOM_TYPE_VALUES = [
  "bedroom",
  "bathroom",
  "kitchen",
  "living_room",
  "dining_room",
  "hallway",
  "utility",
  "office",
  "garage",
  "loft",
  "basement",
  "external",
  "whole_house",
  "other",
] as const;

export type RoomTypeValue = (typeof ROOM_TYPE_VALUES)[number];

export type StatusIcon =
  | "circle"
  | "search"
  | "layers"
  | "listChecks"
  | "alert"
  | "checkCircle"
  | "cart"
  | "truck"
  | "packageOpen"
  | "packageCheck"
  | "check"
  | "pause"
  | "ban";

export interface StatusTone {
  label: string;
  tone:
    | "quiet"
    | "comparing"
    | "attention"
    | "decided"
    | "delivery"
    | "done"
    | "paused"
    | "cancelled";
  icon: StatusIcon;
  className: string;
  strike?: boolean;
}

const quiet =
  "border border-edge bg-surface text-slate";
const comparing =
  "border border-blueprint bg-blueprint-tint text-blueprint";
const attention =
  "border border-rust bg-rust-tint text-rust";
const decided =
  "border border-sage bg-sage-tint text-sage";
const delivery =
  "border border-blueprint bg-blueprint text-surface";
const done =
  "border border-sage bg-sage text-surface";
const paused =
  "border border-edge bg-surface text-slate";
const cancelled =
  "border border-edge bg-surface text-slate line-through";

export const REQUIREMENT_STATUS_TONES: Record<
  RequirementStatusValue,
  StatusTone
> = {
  to_research: {
    label: "To research",
    tone: "quiet",
    icon: "circle",
    className: quiet,
  },
  researching: {
    label: "Researching",
    tone: "quiet",
    icon: "search",
    className: quiet,
  },
  options_available: {
    label: "Alternatives to compare",
    tone: "comparing",
    icon: "layers",
    className: comparing,
  },
  shortlisted: {
    label: "Shortlisted",
    tone: "comparing",
    icon: "listChecks",
    className: comparing,
  },
  awaiting_decision: {
    label: "Waiting for a decision",
    tone: "attention",
    icon: "alert",
    className: attention,
  },
  approved: {
    label: "Chosen",
    tone: "decided",
    icon: "checkCircle",
    className: decided,
  },
  ready_to_purchase: {
    label: "Ready to buy",
    tone: "decided",
    icon: "cart",
    className: decided,
  },
  ordered: {
    label: "Ordered",
    tone: "delivery",
    icon: "truck",
    className: delivery,
  },
  partially_delivered: {
    label: "Partially delivered",
    tone: "delivery",
    icon: "packageOpen",
    className: delivery,
  },
  delivered: {
    label: "Delivered",
    tone: "done",
    icon: "packageCheck",
    className: done,
  },
  installed: {
    label: "Installed",
    tone: "done",
    icon: "check",
    className: done,
  },
  on_hold: {
    label: "On hold",
    tone: "paused",
    icon: "pause",
    className: paused,
  },
  cancelled: {
    label: "Cancelled",
    tone: "cancelled",
    icon: "ban",
    className: cancelled,
    strike: true,
  },
};

export const OPTION_STATUS_TONES: Record<OptionStatusValue, StatusTone> = {
  candidate: {
    label: "Considering",
    tone: "quiet",
    icon: "circle",
    className: quiet,
  },
  shortlisted: {
    label: "Shortlisted",
    tone: "comparing",
    icon: "listChecks",
    className: comparing,
  },
  approved: {
    label: "Chosen",
    tone: "decided",
    icon: "checkCircle",
    className: decided,
  },
  rejected: {
    label: "Rejected",
    tone: "cancelled",
    icon: "ban",
    className: cancelled,
    strike: true,
  },
};

export interface RoomSwatch {
  label: string;
  hex: string;
  className: string;
}

export const ROOM_TYPE_SWATCHES: Record<RoomTypeValue, RoomSwatch> = {
  kitchen: { label: "Kitchen", hex: "#CFE0D3", className: "bg-swatch-sage" },
  bathroom: { label: "Bathroom", hex: "#D4E1EA", className: "bg-swatch-mist" },
  bedroom: { label: "Bedroom", hex: "#DAD6E3", className: "bg-swatch-lilac" },
  living_room: {
    label: "Living room",
    hex: "#E7DFCC",
    className: "bg-swatch-oat",
  },
  dining_room: {
    label: "Dining room",
    hex: "#EBD6D3",
    className: "bg-swatch-rose",
  },
  hallway: { label: "Hallway", hex: "#C9D3DA", className: "bg-swatch-slate" },
  utility: { label: "Utility", hex: "#E9EDEA", className: "bg-swatch-chalk" },
  office: { label: "Office", hex: "#C6D8C2", className: "bg-swatch-moss" },
  garage: { label: "Garage", hex: "#C9D3DA", className: "bg-swatch-slate" },
  loft: { label: "Loft", hex: "#C6D8C2", className: "bg-swatch-moss" },
  basement: { label: "Basement", hex: "#E9EDEA", className: "bg-swatch-chalk" },
  external: { label: "External", hex: "#E9EDEA", className: "bg-swatch-chalk" },
  whole_house: {
    label: "Whole house",
    hex: "#E9EDEA",
    className: "bg-swatch-chalk",
  },
  other: { label: "Other", hex: "#E9EDEA", className: "bg-swatch-chalk" },
};

export function getRequirementTone(status: RequirementStatusValue): StatusTone {
  return REQUIREMENT_STATUS_TONES[status];
}

export function getOptionTone(status: OptionStatusValue): StatusTone {
  return OPTION_STATUS_TONES[status];
}

export function getRoomSwatch(roomType: RoomTypeValue): RoomSwatch {
  return ROOM_TYPE_SWATCHES[roomType];
}
