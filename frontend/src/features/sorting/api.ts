import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type Schemas = components["schemas"];
export type SortList = Schemas["SortList"];
export type SortGroup = Schemas["SortGroup"];
export type SortPlace = Schemas["SortPlace"];
export type SortPhoto = Schemas["SortPhoto"];
export type Placement = Schemas["Placement"];

const URL = "/api/v1/projects/{project_id}/sort-photos/";

export function listPhotosToSort(projectId: string): Promise<SortList> {
  return unwrap<SortList>(
    api.GET(URL, { params: { path: { project_id: projectId } } }),
  );
}

export function addSortPhoto(
  projectId: string,
  body: Pick<SortPhoto, "asset" | "supplier" | "requirement" | "room" | "taken_at">,
  idempotencyKey: string,
): Promise<SortPhoto> {
  return unwrap<SortPhoto>(
    api.POST(URL, {
      params: { path: { project_id: projectId } },
      headers: { "Idempotency-Key": idempotencyKey },
      body: body as SortPhoto,
    }),
  );
}

export async function placePhotos(
  projectId: string,
  placements: Placement[],
): Promise<void> {
  await unwrap(
    api.POST(`${URL}place/`, {
      params: { path: { project_id: projectId } },
      body: { placements },
    }),
  );
}

export async function dismissPhotos(projectId: string, photos: string[]): Promise<void> {
  await unwrap<unknown>(
    api.POST(`${URL}dismiss/`, {
      params: { path: { project_id: projectId } },
      body: { photos },
    }) as unknown as Promise<{ data?: unknown; error?: unknown; response: Response }>,
  );
}
