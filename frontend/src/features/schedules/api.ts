import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import {
  apiErrorMessage,
  hasCapability,
  type Paginated,
} from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

export type ScheduleRevision = components["schemas"]["ScheduleRevision"];
export type ScheduleRevisionCreate =
  components["schemas"]["ScheduleRevisionCreate"];

export interface RevisionListParams {
  limit?: number;
  offset?: number;
}

export async function listRevisions(
  projectId: string,
  params: RevisionListParams = {},
): Promise<Paginated<ScheduleRevision>> {
  return unwrap(
    api.GET("/api/v1/projects/{project_id}/schedule-revisions/", {
      params: { path: { project_id: projectId }, query: params },
    }),
  ) as Promise<Paginated<ScheduleRevision>>;
}

export async function getRevision(
  projectId: string,
  revisionId: string,
): Promise<ScheduleRevision> {
  return unwrap(
    api.GET("/api/v1/projects/{project_id}/schedule-revisions/{id}/", {
      params: { path: { project_id: projectId, id: revisionId } },
    }),
  ) as Promise<ScheduleRevision>;
}

export async function issueRevision(
  projectId: string,
  body: ScheduleRevisionCreate,
  idempotencyKey: string,
): Promise<ScheduleRevision> {
  return unwrap(
    api.POST("/api/v1/projects/{project_id}/schedule-revisions/", {
      params: { path: { project_id: projectId } },
      body,
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  ) as Promise<ScheduleRevision>;
}

/** Download URLs are plain proxy paths (media pattern); the browser follows
 * the attachment disposition. Authorisation happens per request server-side. */
export function revisionPdfUrl(projectId: string, revisionId: string): string {
  return `/api/v1/projects/${projectId}/schedule-revisions/${revisionId}/pdf/`;
}

export function revisionCsvUrl(projectId: string, revisionId: string): string {
  return `/api/v1/projects/${projectId}/schedule-revisions/${revisionId}/csv/`;
}

export function reportUrl(
  projectId: string,
  report: string,
  requirementId?: string,
): string {
  const base = `/api/v1/projects/${projectId}/reports/${report}.csv`;
  return requirementId ? `${base}?requirement=${requirementId}` : base;
}
