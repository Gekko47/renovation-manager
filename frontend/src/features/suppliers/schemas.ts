import { z } from "zod";

export const supplierTypes = ["retailer", "manufacturer", "trade_supplier", "showroom", "other"] as const;
export const supplierTypeSchema = z.enum(supplierTypes);

/** "trade_supplier" reads as "Trade supplier". */
export function storeTypeLabel(type: string | null | undefined): string {
  const text = (type ?? "other").replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Only http(s) addresses may become links; anything else stays plain text.
 * Returns the normalized `url.href`, never the raw input string. */
export function safeHttpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

function isBlankOrHttpUrl(value: string): boolean {
  if (!value) return true;
  try {
    const url = new URL(value);
    return (url.protocol === "http:" || url.protocol === "https:") && Boolean(url.hostname);
  } catch {
    return false;
  }
}

function isBlankOrEmail(value: string): boolean {
  if (!value) return true;
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}

const websiteSchema = z
  .string()
  .trim()
  .max(500, "Website must be 500 characters or fewer.")
  .refine(isBlankOrHttpUrl, "Enter a web address that starts with http:// or https://, or leave this blank.");

const emailSchema = z
  .string()
  .trim()
  .max(254, "Email must be 254 characters or fewer.")
  .refine(isBlankOrEmail, "Enter a valid email address, or leave this blank.");

const phoneSchema = z.string().trim().max(40, "Phone must be 40 characters or fewer.").optional();

export const supplierSchema = z.object({
  name: z.string().trim().min(1, "Enter a store name.").max(200, "Name must be 200 characters or fewer."),
  supplier_type: supplierTypeSchema,
  website: websiteSchema.optional(),
  phone: phoneSchema,
  email: emailSchema.optional(),
  internal_notes: z.string().optional(),
});
export type SupplierValues = z.infer<typeof supplierSchema>;

export const branchSchema = z.object({
  name: z.string().trim().min(1, "Enter a branch name.").max(200, "Name must be 200 characters or fewer."),
  address: z.string().optional(),
  phone: phoneSchema,
  email: emailSchema.optional(),
  internal_notes: z.string().optional(),
});
export type BranchValues = z.infer<typeof branchSchema>;
