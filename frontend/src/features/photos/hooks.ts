"use client";

import { useQuery } from "@tanstack/react-query";

import { getPhotoSummary, listPhotos } from "./api";

const PROCESSING_MS = 2_000;

export const photoKeys = {
  list: (projectId: string) => ["projects", projectId, "photos", "list"] as const,
  summary: (projectId: string) => ["projects", projectId, "photos", "summary"] as const,
};

export function usePhotos(projectId: string) {
  return useQuery({
    queryKey: photoKeys.list(projectId),
    queryFn: () => listPhotos(projectId),
    enabled: Boolean(projectId),
    // A new photo is checked by the server before it can be shown.
    refetchInterval: ({ state }) =>
      state.data?.some((photo) => photo.status === "pending_scan")
        ? PROCESSING_MS
        : false,
  });
}

/** How many photos still need a place, for the whole project and for each room. */
export function usePhotoSummary(projectId: string, enabled = true) {
  return useQuery({
    queryKey: photoKeys.summary(projectId),
    queryFn: () => getPhotoSummary(projectId),
    enabled: Boolean(projectId) && enabled,
  });
}
