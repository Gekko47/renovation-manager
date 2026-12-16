import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type ImportJob = components["schemas"]["ImportJob"];
export type ImportJobCreate = components["schemas"]["ImportJobCreate"];
export type ImportJobStatus = components["schemas"]["ImportJobStatusEnum"];

export async function createImportJob(projectId: string, body: ImportJobCreate): Promise<ImportJob> {
  return unwrap<ImportJob>(
    api.POST("/api/v1/projects/{project_id}/imports/", {
      params: { path: { project_id: projectId } },
      body,
    }),
  );
}

export async function getImportJob(projectId: string, id: string): Promise<ImportJob> {
  return unwrap<ImportJob>(
    api.GET("/api/v1/projects/{project_id}/imports/{id}/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}
