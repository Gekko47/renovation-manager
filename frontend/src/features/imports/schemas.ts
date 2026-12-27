import { z } from "zod";

export const IMPORT_POLL_INTERVAL_MS = 1500;
export const URL_IMPORT_DISABLED_MESSAGE =
  "URL import is not enabled for this server.";

function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return (
      (url.protocol === "http:" || url.protocol === "https:") &&
      Boolean(url.hostname)
    );
  } catch {
    return false;
  }
}

/**
 * URL input validation mirrors the phase 6 product_url check only at a basic
 * level (http(s) with a host). The backend safe_http validator remains the
 * authority and rejects hostile forms with 400 validation_error.
 */
export const importUrlSchema = z.object({
  url: z
    .string()
    .trim()
    .min(1, "Enter a product page URL.")
    .max(2048, "URL must be 2048 characters or fewer.")
    .refine(isHttpUrl, "Enter a valid http(s) URL."),
});
export type ImportUrlValues = z.infer<typeof importUrlSchema>;

export interface ImportOgSuggestion {
  title: string;
  description: string;
  image_url: string;
}

export interface ImportProductSuggestion {
  name: string;
  brand: string;
  sku: string;
  gtin: string;
  price: string;
  price_currency: string;
}

export interface ImportSuggestionResult {
  schema_version: number;
  title: string;
  og: ImportOgSuggestion;
  product: ImportProductSuggestion;
}

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

/**
 * Defensive parser for the untrusted `result` payload (generated type is
 * `unknown`). Only string values are kept; numbers/arrays/objects are ignored
 * rather than coerced, and prices stay display-only strings.
 */
export function parseImportResult(raw: unknown): ImportSuggestionResult | null {
  if (typeof raw !== "object" || raw === null || Array.isArray(raw))
    return null;
  const record = raw as Record<string, unknown>;
  const og = asRecord(record.og);
  const product = asRecord(record.product);
  return {
    schema_version:
      typeof record.schema_version === "number" ? record.schema_version : 1,
    title: asString(record.title),
    og: {
      title: asString(og.title),
      description: asString(og.description),
      image_url: asString(og.image_url),
    },
    product: {
      name: asString(product.name),
      brand: asString(product.brand),
      sku: asString(product.sku),
      gtin: asString(product.gtin),
      price: asString(product.price),
      price_currency: asString(product.price_currency),
    },
  };
}

export const IMPORT_ERROR_MESSAGES: Readonly<Record<string, string>> =
  Object.freeze({
    invalid_url: "That URL could not be used. Enter a full http(s) address.",
    blocked_address:
      "That address is not allowed. Private, local and reserved network addresses are blocked.",
    dns_failure: "The site address could not be found.",
    connect_failure: "The site could not be reached.",
    tls_failure: "The site's secure connection could not be verified.",
    timeout: "The site took too long to respond.",
    too_large: "The page is too large to import.",
    unsupported_content_type: "Only HTML pages can be imported.",
    unsupported_encoding: "The page uses an unsupported compression encoding.",
    http_status: "The site returned an error response.",
    too_many_redirects: "The page redirected too many times.",
    redirect_downgrade: "The page redirected to an insecure address.",
    invalid_response: "The page could not be read as HTML.",
    feature_disabled: URL_IMPORT_DISABLED_MESSAGE,
    forbidden: "You do not have permission to import from that page.",
  });

export function importErrorMessage(code?: string | null): string {
  if (code && IMPORT_ERROR_MESSAGES[code]) return IMPORT_ERROR_MESSAGES[code];
  return "The page could not be imported.";
}

export type ImportSuggestionField =
  "name" | "manufacturer" | "sku" | "barcode" | "description";

export interface ImportFieldSuggestion {
  field: ImportSuggestionField;
  label: string;
  value: string;
}

export interface ImportSuggestions {
  fields: ImportFieldSuggestion[];
  price: { amount: string; currency: string } | null;
  imageUrl: string;
}

function firstNonEmpty(...values: string[]): string {
  for (const value of values) {
    const trimmed = value.trim();
    if (trimmed) return trimmed;
  }
  return "";
}

/**
 * Maps extracted suggestions onto option-form field labels. Nothing here is
 * applied automatically; callers only pass a single field to the form when the
 * user activates its "Use this" button.
 */
export function buildImportSuggestions(
  result: ImportSuggestionResult,
): ImportSuggestions {
  const fields: ImportFieldSuggestion[] = [];
  const name = firstNonEmpty(
    result.product.name,
    result.og.title,
    result.title,
  );
  if (name)
    fields.push({ field: "name", label: "Product name", value: name });
  const manufacturer = firstNonEmpty(result.product.brand);
  if (manufacturer)
    fields.push({
      field: "manufacturer",
      label: "Manufacturer",
      value: manufacturer,
    });
  const sku = firstNonEmpty(result.product.sku);
  if (sku) fields.push({ field: "sku", label: "Product code (SKU)", value: sku });
  const barcode = firstNonEmpty(result.product.gtin);
  if (barcode)
    fields.push({ field: "barcode", label: "Barcode", value: barcode });
  const description = firstNonEmpty(result.og.description);
  if (description)
    fields.push({
      field: "description",
      label: "Description",
      value: description,
    });

  const priceAmount = result.product.price.trim();
  const priceCurrency = result.product.price_currency.trim();
  return {
    fields,
    price: priceAmount
      ? { amount: priceAmount, currency: priceCurrency }
      : null,
    imageUrl: result.og.image_url.trim(),
  };
}
