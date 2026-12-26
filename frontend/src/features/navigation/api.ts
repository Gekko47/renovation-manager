import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type ProjectDetail = components["schemas"]["ProjectDetail"];

export interface ProjectSummary {
  id: string;
  name: string;
  status?: string;
}

export interface ProjectListResponse {
  count: number;
  results: ProjectSummary[];
}

/** Shared query-key helpers match the projects feature cache keys. */
export const navigationProjectKeys = {
  list: ["projects"] as const,
  detail: (id: string) => ["projects", id] as const,
};

export async function fetchProjectList(): Promise<ProjectListResponse> {
  return unwrap<ProjectListResponse>(api.GET("/api/v1/projects/"));
}

export async function fetchProjectDetail(id: string): Promise<ProjectDetail> {
  return unwrap<ProjectDetail>(
    api.GET("/api/v1/projects/{id}/", { params: { path: { id } } }),
  );
}
