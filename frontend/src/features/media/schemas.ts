import { z } from "zod";

export const assetKinds = [
  "photo",
  "technical_sheet",
  "quotation",
  "receipt",
  "business_card",
  "other",
] as const;
export const assetKindSchema = z.enum(assetKinds);

export const uploadSchema = z.object({
  label: z.string().trim().min(1, "Enter a name.").max(200, "Use 200 characters or fewer."),
  caption: z.string().optional(),
  kind: assetKindSchema,
  visibility: z.enum(["internal", "shared"]).optional(),
});
export type UploadValues = z.infer<typeof uploadSchema>;

export const assetPatchSchema = z.object({
  label: z.string().trim().min(1, "Enter a name.").max(200, "Use 200 characters or fewer."),
  caption: z.string().optional(),
});
export type AssetPatchValues = z.infer<typeof assetPatchSchema>;

export const linkSchema = z.object({
  target_type: z.enum(["room", "requirement", "supplier"]),
  target_id: z.string().min(1, "Choose what the photo belongs to."),
});
export type LinkValues = z.infer<typeof linkSchema>;
