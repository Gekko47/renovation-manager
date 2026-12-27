import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type PlacedPhoto = components["schemas"]["Photo"];
export type PhotoPlace = components["schemas"]["PhotoPlace"];
export type PhotoSummary = components["schemas"]["PhotoSummary"];

/** Every photo with its place. Grouping by room needs all of them. */
export async function listPhotos(projectId: string): Promise<PlacedPhoto[]> {
  const page = (offset: number) =>
    unwrap<{ count: number; results: PlacedPhoto[] }>(
      api.GET("/api/v1/projects/{project_id}/photos/", {
        params: {
          path: { project_id: projectId },
          query: { limit: 200, offset: offset || undefined },
        },
      }),
    );
  const first = await page(0);
  const all = [...first.results];
  while (all.length < first.count) {
    const next = await page(all.length);
    if (next.results.length === 0) break;
    all.push(...next.results);
  }
  return all;
}

export function getPhotoSummary(projectId: string): Promise<PhotoSummary> {
  return unwrap<PhotoSummary>(
    api.GET("/api/v1/projects/{project_id}/photos/summary/", {
      params: { path: { project_id: projectId } },
    }),
  );
}
