import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import { apiErrorMessage, hasCapability, type Paginated } from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

export type Decision = components["schemas"]["Decision"];
export type DecisionReason = components["schemas"]["DecisionReason"];
export type TimelineItem = components["schemas"]["TimelineItem"];

/** Create body derived from the generated Decision type (readonly server
 * fields are omitted by Pick; the cast at the call boundary follows the
 * visits/products precedent for openapi-fetch request bodies). */
export type DecisionCreateBody = Pick<Decision, "option" | "quantity" | "note">;

export async function listDecisions(
  projectId: string,
  requirementId: string,
): Promise<Paginated<Decision>> {
  return unwrap<Paginated<Decision>>(
    api.GET("/api/v1/projects/{project_id}/requirements/{requirement_id}/decisions/", {
      params: { path: { project_id: projectId, requirement_id: requirementId } },
    }),
  );
}

export async function createDecision(
  projectId: string,
  requirementId: string,
  body: DecisionCreateBody,
): Promise<Decision> {
  return unwrap<Decision>(
    api.POST("/api/v1/projects/{project_id}/requirements/{requirement_id}/decisions/", {
      params: { path: { project_id: projectId, requirement_id: requirementId } },
      body: body as Decision,
    }),
  );
}

export async function approveDecision(projectId: string, id: string): Promise<Decision> {
  return unwrap<Decision>(
    api.POST("/api/v1/projects/{project_id}/decisions/{id}/approve/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function declineDecision(
  projectId: string,
  id: string,
  body: DecisionReason,
): Promise<Decision> {
  return unwrap<Decision>(
    api.POST("/api/v1/projects/{project_id}/decisions/{id}/decline/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function revokeDecision(
  projectId: string,
  id: string,
  body: DecisionReason,
): Promise<Decision> {
  return unwrap<Decision>(
    api.POST("/api/v1/projects/{project_id}/decisions/{id}/revoke/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}
