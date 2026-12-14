import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import { apiErrorMessage, hasCapability, type Paginated } from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

export type Comment = components["schemas"]["Comment"];

/** Create body derived from the generated Comment type (visits precedent). */
export type CommentCreateBody = Pick<Comment, "requirement" | "option" | "body" | "visibility">;

export interface CommentListParams {
  requirement?: string;
  option?: string;
  limit?: number;
  offset?: number;
}

export async function listComments(
  projectId: string,
  params: CommentListParams = {},
): Promise<Paginated<Comment>> {
  return unwrap<Paginated<Comment>>(
    api.GET("/api/v1/projects/{project_id}/comments/", {
      params: { path: { project_id: projectId }, query: params },
    }),
  );
}

export async function createComment(
  projectId: string,
  body: CommentCreateBody,
): Promise<Comment> {
  return unwrap<Comment>(
    api.POST("/api/v1/projects/{project_id}/comments/", {
      params: { path: { project_id: projectId } },
      body: body as Comment,
    }),
  );
}
