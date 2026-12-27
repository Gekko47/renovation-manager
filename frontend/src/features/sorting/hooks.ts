import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { dismissPhotos, listPhotosToSort, placePhotos, type Placement } from "./api";

// Each answer groups all photos again, and a photo takes 5 to 40 seconds to read.
const POLL_MS = 10_000;

export const sortKey = (projectId: string) =>
  ["projects", projectId, "sort-photos"] as const;

export function usePhotosToSort(projectId: string, enabled = true) {
  return useQuery({
    queryKey: sortKey(projectId),
    queryFn: () => listPhotosToSort(projectId),
    enabled,
    // Photos are read one by one on the server; show each as it is done.
    refetchInterval: ({ state }) => (state.data?.waiting ? POLL_MS : false),
  });
}

function useSortChange<T>(projectId: string, change: (value: T) => Promise<void>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: change,
    // Also after a refusal: someone else may have sorted the same photos.
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["projects", projectId] }),
  });
}

export const usePlacePhotos = (projectId: string) =>
  useSortChange(projectId, (placements: Placement[]) =>
    placePhotos(projectId, placements),
  );

export const useDismissPhotos = (projectId: string) =>
  useSortChange(projectId, (photos: string[]) => dismissPhotos(projectId, photos));
