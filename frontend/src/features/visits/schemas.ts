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
  branch: z.string(),
  visited_on: dateString,
  internal_notes: z.string(),
  requirements: z.array(z.string()),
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

/** Finishing a visit: both parts are optional. */
export const finishVisitSchema = z
  .object({
    internal_notes: z.string(),
    follow_up: z.string().trim().max(2000, "Use 2000 characters or fewer."),
    due_on: z.string(),
  })
  .refine((values) => !values.follow_up || dateString.safeParse(values.due_on).success, {
    path: ["due_on"],
    message: "Enter a date for the follow-up.",
  });
export type FinishVisitValues = z.infer<typeof finishVisitSchema>;
