import { z } from "zod";

export const roomTypes = [
  "bedroom", "bathroom", "kitchen", "living_room", "dining_room", "hallway",
  "utility", "office", "garage", "loft", "basement", "external", "whole_house", "other",
] as const;
export const roomTypeSchema = z.enum(roomTypes);

export const requirementStatuses = [
  "to_research", "researching", "options_available", "shortlisted", "awaiting_decision",
  "approved", "ready_to_purchase", "ordered", "partially_delivered", "delivered",
  "installed", "on_hold", "cancelled",
] as const;
export const requirementStatusSchema = z.enum(requirementStatuses);

export const priorities = ["low", "normal", "high", "critical"] as const;
export const prioritySchema = z.enum(priorities);

export const units = [
  "each", "metre", "square_metre", "cubic_metre", "litre", "kilogram",
  "hour", "day", "set", "box", "pack", "other",
] as const;
export const unitSchema = z.enum(units);

const positiveDecimal = z
  .string()
  .regex(/^\d+(\.\d+)?$/, "Enter a decimal number, for example 2 or 2.5.")
  .refine((v) => Number(v) > 0, "Quantity must be greater than zero.");

const nonNegativeDecimal = z
  .string()
  .regex(/^\d+(\.\d+)?$/, "Enter a decimal number, for example 10 or 10.50.")
  .refine((v) => Number(v) >= 0, "Must be zero or greater.");

export const roomSchema = z.object({
  name: z.string().trim().min(1, "Enter a room name."),
  room_type: roomTypeSchema,
  level: z.string().max(40, "Level must be 40 characters or fewer.").optional(),
  description: z.string().optional(),
  internal_notes: z.string().optional(),
});
export type RoomValues = z.infer<typeof roomSchema>;

export const categorySchema = z.object({
  name: z.string().trim().min(1, "Enter a name for the type."),
});
export type CategoryValues = z.infer<typeof categorySchema>;

export const requirementSchema = z.object({
  name: z.string().trim().min(1, "Enter a requirement name."),
  category: z.string().min(1, "Choose a category."),
  room: z.string().optional(),
  description: z.string().optional(),
  quantity: positiveDecimal,
  unit: unitSchema,
  priority: prioritySchema,
  estimated_unit_cost: z.union([nonNegativeDecimal, z.literal("")]).optional(),
  needed_by: z.string().optional(),
  allow_multiple_selections: z.boolean().optional(),
  installation_notes: z.string().optional(),
  technical_notes: z.string().optional(),
  internal_notes: z.string().optional(),
});
export type RequirementValues = z.infer<typeof requirementSchema>;

export const transitionSchema = z.object({
  to: requirementStatusSchema,
  reason: z.string().max(500, "Reason must be 500 characters or fewer.").optional(),
});
export type TransitionValues = z.infer<typeof transitionSchema>;
