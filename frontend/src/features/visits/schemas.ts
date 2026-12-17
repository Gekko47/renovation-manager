import { z } from "zod";

const dateString = z
  .string()
  .trim()
  .min(1, "Enter a date.")
  .refine(
    (value) => /^\d{4}-\d{2}-\d{2}$/.test(value),
    "Enter a date as YYYY-MM-DD.",
  );

export const visitSchema = z.object({
  supplier: z.string().trim().min(1, "Choose a supplier."),
  branch: z.string().optional(),
  visited_on: dateString,
  internal_notes: z.string().optional(),
  // UI-only context used to narrow the item and alternative pickers.
  room: z.string().optional(),
  category: z.string().optional(),
  requirements: z.array(z.string()).optional(),
  options: z.array(z.string()).optional(),
});
export type VisitValues = z.infer<typeof visitSchema>;

export const visitActionSchema = z.object({
  description: z
    .string()
    .trim()
    .min(1, "Enter a description.")
    .max(2000, "Description must be 2000 characters or fewer."),
  due_on: dateString,
});
export type VisitActionValues = z.infer<typeof visitActionSchema>;
