import { z } from "zod";

export const commentSchema = z.object({
  body: z
    .string()
    .trim()
    .min(1, "Enter a comment.")
    .max(4000, "Comment must be 4000 characters or fewer."),
  visibility: z.enum(["internal", "shared"]),
});
export type CommentValues = z.infer<typeof commentSchema>;
