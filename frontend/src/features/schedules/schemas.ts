import { z } from "zod";

export const issueRevisionSchema = z.object({
  title: z.string().trim().min(1, "Enter a title.").max(200),
  notes: z.string().optional(),
  room_id: z.string().optional(),
  category_id: z.string().optional(),
  include_prices: z.boolean(),
  shared_with_external: z.boolean(),
});
export type IssueRevisionValues = z.infer<typeof issueRevisionSchema>;
