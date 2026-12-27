import { z } from "zod";

/** Quantity stays a decimal string end-to-end (never converted to number
 * for arithmetic); validation is textual: digits with up to 3 decimal
 * places and at least one non-zero digit. */
export const quantityString = z
  .string()
  .trim()
  .min(1, "Enter a quantity.")
  .refine((value) => /^\d+(\.\d{1,3})?$/.test(value), "Enter a number with up to 3 decimal places.")
  .refine((value) => /[1-9]/.test(value), "Quantity must be greater than zero.");

export const proposeDecisionSchema = z.object({
  option: z.string().trim().min(1, "Choose an alternative."),
  quantity: quantityString,
  note: z.string().max(2000, "Note must be 2000 characters or fewer.").optional(),
});
export type ProposeDecisionValues = z.infer<typeof proposeDecisionSchema>;

export const decisionReasonSchema = z.object({
  reason: z.string().max(500, "Reason must be 500 characters or fewer.").optional(),
});
export type DecisionReasonValues = z.infer<typeof decisionReasonSchema>;
