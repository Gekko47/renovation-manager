import { z } from "zod";

export const optionStatuses = ["candidate", "shortlisted", "rejected", "approved"] as const;
export const optionStatusSchema = z.enum(optionStatuses);

export const dimensionUnits = ["mm", "cm", "m", "in"] as const;
export const dimensionUnitSchema = z.enum(dimensionUnits);

export const availabilities = ["unknown", "in_stock", "to_order", "discontinued"] as const;
export const availabilitySchema = z.enum(availabilities);

export const priceSources = ["manual", "quote", "website", "in_store", "other"] as const;
export const priceSourceSchema = z.enum(priceSources);

export const taxBases = ["inclusive", "exclusive"] as const;
export const taxBasisSchema = z.enum(taxBases);

/** GTIN check digit (ADR 0019 M9): from the right of the body, weights 3,1,3,1… */
export function gtinCheckDigitOk(digits: string): boolean {
  if (!/^\d+$/.test(digits) || digits.length < 2) return false;
  const body = digits.slice(0, -1);
  const check = Number(digits.slice(-1));
  let total = 0;
  for (let i = 0; i < body.length; i += 1) {
    const digit = Number(body[body.length - 1 - i]);
    total += digit * (i % 2 === 0 ? 3 : 1);
  }
  return (10 - (total % 10)) % 10 === check;
}

/**
 * Mirror of backend `validate_barcode`: blank allowed; trimmed; ≤64 printable;
 * all-digit strings of length 8/12/13/14 must pass the GTIN check digit.
 */
export function isValidBarcode(raw: string): boolean {
  const value = raw.trim();
  if (!value) return true;
  if (value.length > 64) return false;
  // Printable: reject spaces and C0/C1 control characters and DEL.
  // Python `isprintable()` is False for space too, so internal spaces fail.
  if (/[\u0000-\u0020\u007f-\u009f]/.test(value)) return false;
  if (/^\d+$/.test(value) && [8, 12, 13, 14].includes(value.length)) {
    return gtinCheckDigitOk(value);
  }
  return true;
}

const barcodeSchema = z
  .string()
  .trim()
  .max(64, "Barcode must be 64 characters or fewer.")
  .refine(isValidBarcode, "Enter a valid barcode (GTIN check digit must pass for 8/12/13/14-digit codes).")
  .optional();

function isBlankOrHttpUrl(value: string): boolean {
  if (!value) return true;
  try {
    const url = new URL(value);
    return (url.protocol === "http:" || url.protocol === "https:") && Boolean(url.hostname);
  } catch {
    return false;
  }
}

const productUrlSchema = z
  .string()
  .trim()
  .max(500, "Product URL must be 500 characters or fewer.")
  .refine(isBlankOrHttpUrl, "Enter a valid http(s) URL, or leave this blank.")
  .optional();

const shortText = (label: string) =>
  z.string().trim().max(200, `${label} must be 200 characters or fewer.`).optional();

const longText = z.string().optional();

const dimensionSchema = z
  .union([
    z.literal(""),
    z
      .string()
      // Accept the ".5" form the backend Decimal parser accepts.
      .regex(/^(\d+(\.\d*)?|\.\d+)$/, "Enter a decimal number, for example 600 or 12.5.")
      .refine((v) => Number(v) >= 0, "Must be zero or greater."),
  ])
  .optional();

export const specificationEntrySchema = z.strictObject({
  name: z.string().trim().min(1, "Enter a specification name.").max(200, "Name must be 200 characters or fewer."),
  value: z
    .string()
    .trim()
    .min(1, "Enter a specification value.")
    .max(200, "Value must be 200 characters or fewer."),
  unit: z.string().trim().max(200, "Unit must be 200 characters or fewer.").optional(),
});
export type SpecificationEntry = z.infer<typeof specificationEntrySchema>;

export const specificationsSchema = z
  .array(specificationEntrySchema)
  .max(50, "At most 50 specifications are allowed.")
  .optional();

export const optionSchema = z.object({
  name: z.string().trim().min(1, "Enter a product name.").max(200, "Name must be 200 characters or fewer."),
  requirement: z.string().optional(),
  is_draft: z.boolean().optional(),
  description: longText,
  manufacturer: shortText("Manufacturer"),
  model_number: shortText("Model number"),
  sku: shortText("SKU"),
  barcode: barcodeSchema,
  range_name: shortText("Range name"),
  variant: shortText("Variant"),
  style: shortText("Style"),
  colour: shortText("Colour"),
  colour_code: shortText("Colour code"),
  finish: shortText("Finish"),
  material: shortText("Material"),
  width: dimensionSchema,
  height: dimensionSchema,
  depth: dimensionSchema,
  dimension_unit: dimensionUnitSchema.optional(),
  specifications: specificationsSchema,
  warranty_info: longText,
  certifications: longText,
  product_url: productUrlSchema,
  installation_notes: longText,
  technical_notes: longText,
  internal_notes: longText,
});
export type OptionValues = z.infer<typeof optionSchema>;

export const optionStatusTransitionSchema = z.object({
  to: optionStatusSchema,
  reason: z.string().trim().max(500, "Reason must be 500 characters or fewer.").optional(),
});
export type OptionStatusTransitionValues = z.infer<typeof optionStatusTransitionSchema>;

const leadTimeSchema = z
  .union([
    z.literal(""),
    z
      .string()
      .regex(/^\d+$/, "Enter a whole number of days, zero or greater."),
  ])
  .optional();

export const offerSchema = z.object({
  supplier: z.string().min(1, "Choose a store."),
  branch: z.string().optional(),
  supplier_sku: shortText("Code"),
  availability: availabilitySchema.optional(),
  lead_time_days: leadTimeSchema,
  internal_notes: longText,
});
export type OfferValues = z.infer<typeof offerSchema>;

/**
 * Decimal string capped at `maxDp` decimal places, matching the backend
 * DecimalField precision (amount (12,4), tax_rate (5,2)). Accepts the ".5"
 * form the backend Decimal parser accepts.
 */
const decimalString = (label: string, maxDp: number) =>
  z
    .string()
    .regex(
      new RegExp(`^(\\d+(\\.\\d{0,${maxDp}})?|\\.\\d{1,${maxDp}})$`),
      `Enter a decimal number for ${label}, for example 10 or 10.50.`,
    );

function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

const currencySchema = z
  .string()
  .trim()
  .transform((v) => v.toUpperCase())
  .pipe(z.string().regex(/^[A-Z]{3}$/, "Enter a 3-letter currency code, for example EUR."));

export const offerPriceSchema = z
  .object({
    amount: decimalString("amount", 4).refine((v) => Number(v) >= 0, "Amount must be zero or greater."),
    currency: currencySchema,
    tax_basis: taxBasisSchema.optional(),
    tax_rate: z
      .union([
        z.literal(""),
        decimalString("tax rate", 2).refine(
          (v) => Number(v) >= 0 && Number(v) <= 100,
          "Tax rate must be between 0 and 100.",
        ),
      ])
      .optional(),
    captured_on: z
      .string()
      .trim()
      .min(1, "Enter the date the price was captured.")
      .refine(isIsoDate, "Enter a valid date (YYYY-MM-DD)."),
    valid_until: z
      .union([z.literal(""), z.string().trim().refine(isIsoDate, "Enter a valid date (YYYY-MM-DD).")])
      .optional(),
    source: priceSourceSchema.optional(),
    source_reference: z
      .string()
      .trim()
      .max(200, "Source reference must be 200 characters or fewer.")
      .optional(),
  })
  .superRefine((values, ctx) => {
    if (values.valid_until && values.valid_until < values.captured_on) {
      ctx.addIssue({
        code: "custom",
        path: ["valid_until"],
        message: "Valid until must be on or after the captured date.",
      });
    }
  });
export type OfferPriceValues = z.infer<typeof offerPriceSchema>;

/** Adding a store takes its price in the project currency along. */
export const newOfferSchema = offerSchema.extend({
  amount: z.union([z.literal(""), decimalString("the price", 4)]).optional(),
});
export type NewOfferValues = z.infer<typeof newOfferSchema>;

const optionalCaptureAmount = z
  .union([
    z.literal(""),
    decimalString("price", 4).refine((v) => Number(v) >= 0, "Price must be zero or greater."),
  ])
  .optional();

export const captureSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, "Enter a product name.")
      .max(200, "Name must be 200 characters or fewer."),
    description: z.string().optional(),
    barcode: barcodeSchema,
    requirement_id: z.string().optional(),
    supplier_id: z.string().optional(),
    price_amount: optionalCaptureAmount,
    price_currency: z.union([z.literal(""), currencySchema]).optional(),
  })
  .superRefine((values, ctx) => {
    if (values.price_amount && !values.supplier_id) {
      ctx.addIssue({
        code: "custom",
        path: ["supplier_id"],
        message: "Choose the store this price is from.",
      });
    }
    if (values.price_amount && !values.price_currency?.trim()) {
      ctx.addIssue({
        code: "custom",
        path: ["price_currency"],
        message: "Enter the currency for the price.",
      });
    }
  });
export type CaptureValues = z.infer<typeof captureSchema>;
