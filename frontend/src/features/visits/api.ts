import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import { apiErrorMessage, hasCapability, type Paginated } from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

export type SupplierVisit = components["schemas"]["SupplierVisit"];
export type PatchedSupplierVisit = components["schemas"]["PatchedSupplierVisit"];
export type VisitAction = components["schemas"]["VisitAction"];
export type PatchedVisitAction = components["schemas"]["PatchedVisitAction"];

export interface VisitListParams {
  supplier?: string;
  requirement?: string;
  option?: string;
  visited_from?: string;
  visited_to?: string;
  archived?: boolean;
  ordering?: string;
  limit?: number;
  offset?: number;
}

export async function listVisits(
  projectId: string,
  params: VisitListParams = {},
): Promise<Paginated<SupplierVisit>> {
  return unwrap<Paginated<SupplierVisit>>(
    api.GET("/api/v1/projects/{project_id}/visits/", {
      params: { path: { project_id: projectId }, query: params },
    }),
  );
}

export async function getVisit(projectId: string, id: string): Promise<SupplierVisit> {
  return unwrap<SupplierVisit>(
    api.GET("/api/v1/projects/{project_id}/visits/{id}/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

/** Create bodies use the generated partial (Patched*) types: server-owned
 * fields (id/project/visited_by/archived_*) are read-only in the schema and
 * must not be sent. The single cast at this API boundary satisfies
 * openapi-fetch's generated request-body type (suppliers precedent). */
export type VisitCreateBody = PatchedSupplierVisit;
export type VisitActionCreateBody = PatchedVisitAction;

export async function createVisit(projectId: string, body: VisitCreateBody): Promise<SupplierVisit> {
  return unwrap<SupplierVisit>(
    api.POST("/api/v1/projects/{project_id}/visits/", {
      params: { path: { project_id: projectId } },
      body: body as SupplierVisit,
    }),
  );
}

export async function updateVisit(
  projectId: string,
  id: string,
  body: PatchedSupplierVisit,
): Promise<SupplierVisit> {
  return unwrap<SupplierVisit>(
    api.PATCH("/api/v1/projects/{project_id}/visits/{id}/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function archiveVisit(projectId: string, id: string): Promise<SupplierVisit> {
  return unwrap<SupplierVisit>(
    api.POST("/api/v1/projects/{project_id}/visits/{id}/archive/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function restoreVisit(projectId: string, id: string): Promise<SupplierVisit> {
  return unwrap<SupplierVisit>(
    api.POST("/api/v1/projects/{project_id}/visits/{id}/restore/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function listVisitActions(
  projectId: string,
  visitId: string,
): Promise<Paginated<VisitAction>> {
  return unwrap<Paginated<VisitAction>>(
    api.GET("/api/v1/projects/{project_id}/visits/{visit_id}/actions/", {
      params: { path: { project_id: projectId, visit_id: visitId } },
    }),
  );
}

export async function getVisitAction(
  projectId: string,
  visitId: string,
  id: string,
): Promise<VisitAction> {
  return unwrap<VisitAction>(
    api.GET("/api/v1/projects/{project_id}/visits/{visit_id}/actions/{id}/", {
      params: { path: { project_id: projectId, visit_id: visitId, id } },
    }),
  );
}

export async function createVisitAction(
  projectId: string,
  visitId: string,
  body: VisitActionCreateBody,
): Promise<VisitAction> {
  return unwrap<VisitAction>(
    api.POST("/api/v1/projects/{project_id}/visits/{visit_id}/actions/", {
      params: { path: { project_id: projectId, visit_id: visitId } },
      body: body as VisitAction,
    }),
  );
}

export async function updateVisitAction(
  projectId: string,
  visitId: string,
  id: string,
  body: PatchedVisitAction,
): Promise<VisitAction> {
  return unwrap<VisitAction>(
    api.PATCH("/api/v1/projects/{project_id}/visits/{visit_id}/actions/{id}/", {
      params: { path: { project_id: projectId, visit_id: visitId, id } },
      body,
    }),
  );
}

export async function completeVisitAction(
  projectId: string,
  visitId: string,
  id: string,
): Promise<VisitAction> {
  return unwrap<VisitAction>(
    api.POST("/api/v1/projects/{project_id}/visits/{visit_id}/actions/{id}/complete/", {
      params: { path: { project_id: projectId, visit_id: visitId, id } },
    }),
  );
}
