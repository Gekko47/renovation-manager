"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  archiveCategory,
  archiveRequirement,
  archiveRoom,
  createCategory,
  createRequirement,
  createRoom,
  getDashboard,
  getRequirement,
  getRequirementHistory,
  getRoom,
  listCategories,
  listRequirements,
  listRoomItems,
  listRooms,
  restoreCategory,
  restoreRequirement,
  restoreRoom,
  transitionRequirement,
  updateCategory,
  updateRequirement,
  updateRoom,
  type Category,
  type PatchedCategory,
  type PatchedRequirement,
  type PatchedRoom,
  type Requirement,
  type RequirementListParams,
  type Room,
  type RoomItemScope,
  type TransitionBody,
} from "./api";

export const requirementKeys = {
  dashboard: (id: string) => ["projects", id, "dashboard"] as const,
  categories: (id: string, archived = false) => ["projects", id, "categories", archived] as const,
  rooms: (id: string, archived = false) => ["projects", id, "rooms", archived] as const,
  room: (id: string, roomId: string) => ["projects", id, "rooms", roomId] as const,
  roomItems: (id: string, scope: RoomItemScope) => ["projects", id, "room-items", scope] as const,
  requirements: (id: string, params: RequirementListParams) => ["projects", id, "requirements", params] as const,
  requirement: (id: string, reqId: string) => ["projects", id, "requirements", reqId] as const,
  history: (id: string, reqId: string) => ["projects", id, "requirements", reqId, "history"] as const,
};

export function useDashboard(projectId: string) {
  return useQuery({
    queryKey: requirementKeys.dashboard(projectId),
    queryFn: () => getDashboard(projectId),
    enabled: Boolean(projectId),
  });
}

export function useCategories(projectId: string, archived = false) {
  return useQuery({
    queryKey: requirementKeys.categories(projectId, archived),
    queryFn: () => listCategories(projectId, archived),
    enabled: Boolean(projectId),
  });
}

export function useRooms(projectId: string, archived = false, enabled = true) {
  return useQuery({
    queryKey: requirementKeys.rooms(projectId, archived),
    queryFn: () => listRooms(projectId, archived),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useRoom(projectId: string, roomId: string) {
  return useQuery({
    queryKey: requirementKeys.room(projectId, roomId),
    queryFn: () => getRoom(projectId, roomId),
    enabled: Boolean(projectId && roomId),
  });
}

export function useRoomItems(projectId: string, scope: RoomItemScope, enabled = true) {
  return useQuery({
    queryKey: requirementKeys.roomItems(projectId, scope),
    queryFn: () => listRoomItems(projectId, scope),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useRequirements(projectId: string, params: RequirementListParams = {}, enabled = true) {
  return useQuery({
    queryKey: requirementKeys.requirements(projectId, params),
    queryFn: () => listRequirements(projectId, params),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useRequirement(projectId: string, reqId: string) {
  return useQuery({
    queryKey: requirementKeys.requirement(projectId, reqId),
    queryFn: () => getRequirement(projectId, reqId),
    enabled: Boolean(projectId && reqId),
  });
}

export function useRequirementHistory(projectId: string, reqId: string, enabled = true) {
  return useQuery({
    queryKey: requirementKeys.history(projectId, reqId),
    queryFn: () => getRequirementHistory(projectId, reqId),
    enabled: Boolean(projectId && reqId) && enabled,
  });
}

function useInvalidate(projectId: string) {
  const queryClient = useQueryClient();
  return () => {
    // Cancel first: invalidation alone reuses an in-flight *first* load, which
    // can predate the write and leave the list stale.
    const filter = { queryKey: ["projects", projectId] };
    void queryClient.cancelQueries(filter).then(() => queryClient.invalidateQueries(filter));
  };
}

export function useCreateCategory(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (body: Category) => createCategory(projectId, body),
    onSuccess: invalidate,
  });
}
export function useUpdateCategory(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: PatchedCategory }) => updateCategory(projectId, id, body),
    onSuccess: invalidate,
  });
}
export function useArchiveCategory(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => archiveCategory(projectId, id),
    onSuccess: invalidate,
  });
}
export function useRestoreCategory(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => restoreCategory(projectId, id),
    onSuccess: invalidate,
  });
}
export function useCreateRoom(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (body: Room) => createRoom(projectId, body),
    onSuccess: invalidate,
  });
}
/**
 * Several rooms at once. Lists refresh only after the last one: `/rooms` leaves
 * the page as soon as a room exists, which would interrupt the rest.
 */
export function useCreateRooms(projectId: string) {
  const queryClient = useQueryClient();
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: async ({ bodies, onCreated }: { bodies: Room[]; onCreated: (body: Room) => void }) => {
      for (const body of bodies) {
        await createRoom(projectId, body);
        onCreated(body);
      }
    },
    onSuccess: invalidate,
    // Keep the page and its error, but let the next screen load fresh lists.
    onError: () =>
      queryClient.invalidateQueries({
        queryKey: ["projects", projectId],
        refetchType: "none",
      }),
  });
}
export function useUpdateRoom(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: PatchedRoom }) => updateRoom(projectId, id, body),
    onSuccess: invalidate,
  });
}
export function useArchiveRoom(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => archiveRoom(projectId, id),
    onSuccess: invalidate,
  });
}
export function useRestoreRoom(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => restoreRoom(projectId, id),
    onSuccess: invalidate,
  });
}
export function useCreateRequirement(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (body: Requirement) => createRequirement(projectId, body),
    onSuccess: invalidate,
  });
}
export function useUpdateRequirement(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body, version }: { id: string; body: PatchedRequirement; version?: string }) =>
      updateRequirement(projectId, id, body, version),
    onSuccess: invalidate,
  });
}
export function useArchiveRequirement(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => archiveRequirement(projectId, id),
    onSuccess: invalidate,
  });
}
export function useRestoreRequirement(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => restoreRequirement(projectId, id),
    onSuccess: invalidate,
  });
}
export function useTransitionRequirement(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: TransitionBody }) => transitionRequirement(projectId, id, body),
    onSuccess: invalidate,
  });
}
