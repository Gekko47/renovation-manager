"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  archiveVisit,
  completeVisitAction,
  createVisit,
  createVisitAction,
  getVisit,
  getVisitAction,
  listVisitActions,
  listVisits,
  restoreVisit,
  updateVisit,
  updateVisitAction,
  type PatchedSupplierVisit,
  type PatchedVisitAction,
  type VisitActionCreateBody,
  type VisitCreateBody,
  type VisitListParams,
} from "./api";

export const visitKeys = {
  visits: (id: string, params: VisitListParams) => ["projects", id, "visits", params] as const,
  visit: (id: string, visitId: string) => ["projects", id, "visits", visitId] as const,
  actions: (id: string, visitId: string) => ["projects", id, "visits", visitId, "actions"] as const,
  action: (id: string, visitId: string, actionId: string) =>
    ["projects", id, "visits", visitId, "actions", actionId] as const,
};

export function useVisits(projectId: string, params: VisitListParams = {}, enabled = true) {
  return useQuery({
    queryKey: visitKeys.visits(projectId, params),
    queryFn: () => listVisits(projectId, params),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useVisit(projectId: string, visitId: string, enabled = true) {
  return useQuery({
    queryKey: visitKeys.visit(projectId, visitId),
    queryFn: () => getVisit(projectId, visitId),
    enabled: Boolean(projectId && visitId) && enabled,
  });
}

export function useVisitActions(projectId: string, visitId: string, enabled = true) {
  return useQuery({
    queryKey: visitKeys.actions(projectId, visitId),
    queryFn: () => listVisitActions(projectId, visitId),
    enabled: Boolean(projectId && visitId) && enabled,
  });
}

export function useVisitAction(projectId: string, visitId: string, actionId: string, enabled = true) {
  return useQuery({
    queryKey: visitKeys.action(projectId, visitId, actionId),
    queryFn: () => getVisitAction(projectId, visitId, actionId),
    enabled: Boolean(projectId && visitId && actionId) && enabled,
  });
}

function useInvalidate(projectId: string) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "visits"] });
    // Visit archive/restore changes which visit-linked assets are visible.
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "assets"] });
  };
}

export function useCreateVisit(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (body: VisitCreateBody) => createVisit(projectId, body),
    onSuccess: invalidate,
  });
}
export function useUpdateVisit(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: PatchedSupplierVisit }) =>
      updateVisit(projectId, id, body),
    onSuccess: invalidate,
  });
}
export function useArchiveVisit(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({ mutationFn: (id: string) => archiveVisit(projectId, id), onSuccess: invalidate });
}
export function useRestoreVisit(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({ mutationFn: (id: string) => restoreVisit(projectId, id), onSuccess: invalidate });
}
export function useCreateVisitAction(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ visitId, body }: { visitId: string; body: VisitActionCreateBody }) =>
      createVisitAction(projectId, visitId, body),
    onSuccess: invalidate,
  });
}
export function useUpdateVisitAction(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ visitId, id, body }: { visitId: string; id: string; body: PatchedVisitAction }) =>
      updateVisitAction(projectId, visitId, id, body),
    onSuccess: invalidate,
  });
}
export function useCompleteVisitAction(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ visitId, id }: { visitId: string; id: string }) =>
      completeVisitAction(projectId, visitId, id),
    onSuccess: invalidate,
  });
}
