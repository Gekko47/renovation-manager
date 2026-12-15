import { z } from "zod";

/**
 * Money is a decimal string end-to-end: validated textually (regex only,
 * never Number/parseFloat) and sent to the backend unchanged. All totals
 * come from the backend; the frontend never computes them.
 */
export const nonNegativeDecimalString = z
  .string()
  .trim()
  .min(1, "Enter an amount.")
  .refine(
    (value) => /^\d+(\.\d{1,2})?$/.test(value),
    "Enter a non-negative amount with up to 2 decimal places.",
  );

export const allocationCreateSchema = z
  .object({
    scope: z.enum(["project", "category", "room"]),
    category: z.string().optional(),
    room: z.string().optional(),
    amount: nonNegativeDecimalString,
    contingency_amount: z
      .string()
      .trim()
      .refine(
        (value) => value === "" || /^\d+(\.\d{1,2})?$/.test(value),
        "Enter a non-negative amount with up to 2 decimal places.",
      )
      .optional(),
    notes: z.string().optional(),
  })
  .superRefine((values, ctx) => {
    if (values.scope === "category" && !values.category) {
      ctx.addIssue({
        code: "custom",
        path: ["category"],
        message: "Choose a category.",
      });
    }
    if (values.scope === "room" && !values.room) {
      ctx.addIssue({
        code: "custom",
        path: ["room"],
        message: "Choose a room.",
      });
    }
    // Zero check is textual only (regex-normalised): "0", "0.0", "0.00",
    // "00.00" are all zero. Never Number()/parseFloat on money.
    if (
      values.scope !== "project" &&
      values.contingency_amount &&
      values.contingency_amount !== "" &&
      !/^0+(\.0{1,2})?$/.test(values.contingency_amount.trim())
    ) {
      ctx.addIssue({
        code: "custom",
        path: ["contingency_amount"],
        message: "Contingency is only allowed on project-scope allocations.",
      });
    }
  });
export type AllocationCreateValues = z.infer<typeof allocationCreateSchema>;

export const allocationPatchSchema = z.object({
  amount: nonNegativeDecimalString,
  contingency_amount: z
    .string()
    .trim()
    .refine(
      (value) => value === "" || /^\d+(\.\d{1,2})?$/.test(value),
      "Enter a non-negative amount with up to 2 decimal places.",
    )
    .optional(),
  notes: z.string().optional(),
});
export type AllocationPatchValues = z.infer<typeof allocationPatchSchema>;
