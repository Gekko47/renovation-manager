"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  approveDecision,
  createDecision,
  declineDecision,
  listDecisions,
  revokeDecision,
  type DecisionCreateBody,
  type DecisionReason,
} from "./api";

export const decisionKeys = {
  decisions: (id: string, requirementId: string) =>
    ["projects", id, "requirements", requirementId, "decisions"] as const,
};

/** Decisions are internal-only: callers pass enabled=false for external
 * members so no decisions request is ever fired for them (ADR 0021 M11). */
export function useDecisions(projectId: string, requirementId: string, enabled = true) {
  return useQuery({
    queryKey: decisionKeys.decisions(projectId, requirementId),
    queryFn: () => listDecisions(projectId, requirementId),
    enabled: Boolean(projectId && requirementId) && enabled,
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

export function useCreateDecision(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ requirementId, body }: { requirementId: string; body: DecisionCreateBody }) =>
      createDecision(projectId, requirementId, body),
    onSuccess: invalidate,
  });
}

export function useApproveDecision(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => approveDecision(projectId, id),
    onSuccess: invalidate,
  });
}

export function useDeclineDecision(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: DecisionReason }) =>
      declineDecision(projectId, id, body),
    onSuccess: invalidate,
  });
}

export function useRevokeDecision(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: DecisionReason }) =>
      revokeDecision(projectId, id, body),
    onSuccess: invalidate,
  });
}
