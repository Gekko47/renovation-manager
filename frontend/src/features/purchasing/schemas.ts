import { z } from "zod";

const dateString = z
  .string()
  .trim()
  .min(1, "Enter a date.")
  .refine((value) => /^\d{4}-\d{2}-\d{2}$/.test(value), "Enter a date as YYYY-MM-DD.");

export const createOrderSchema = z.object({
  supplier: z.string().trim().min(1, "Choose a supplier."),
});
export type CreateOrderValues = z.infer<typeof createOrderSchema>;

export const scheduleDeliverySchema = z.object({
  expected_on: dateString,
});
export type ScheduleDeliveryValues = z.infer<typeof scheduleDeliverySchema>;

export const positiveDecimal = z
  .string()
  .trim()
  .min(1, "Enter a quantity.")
  .refine((value) => {
    const n = Number(value);
    return Number.isFinite(n) && n > 0;
  }, "Quantity must be greater than zero.");
