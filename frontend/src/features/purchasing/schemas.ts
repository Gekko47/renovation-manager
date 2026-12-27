import { z } from "zod";

export const createOrderSchema = z.object({
  supplier: z.string().trim().min(1, "Choose a store."),
});
export type CreateOrderValues = z.infer<typeof createOrderSchema>;

export const positiveDecimal = z
  .string()
  .trim()
  .min(1, "Enter a quantity.")
  .refine((value) => {
    const n = Number(value);
    return Number.isFinite(n) && n > 0;
  }, "Enter a number above zero.");

export const unitPriceSchema = z
  .string()
  .trim()
  .min(1, "Enter a price.")
  .regex(/^\d+(\.\d{1,4})?$/, "Enter an amount such as 12.50.");
