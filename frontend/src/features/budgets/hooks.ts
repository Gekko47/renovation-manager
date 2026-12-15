"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createAllocation,
  getBudgetSummary,
  listAllocations,
  updateAllocation,
  type AllocationCreateBody,
  type AllocationListParams,
  type PatchedBudgetAllocation,
} from "./api";

export const budgetKeys = {
  summary: (id: string) => ["projects", id, "budget"] as const,
  allocations: (id: string, params: AllocationListParams = {}) =>
    ["projects", id, "budget", "allocations", params] as const,
};

export function useBudgetSummary(projectId: string, enabled = true) {
  return useQuery({
    queryKey: budgetKeys.summary(projectId),
    queryFn: () => getBudgetSummary(projectId),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useAllocations(
  projectId: string,
  params: AllocationListParams = {},
  enabled = true,
) {
  return useQuery({
    queryKey: budgetKeys.allocations(projectId, params),
    queryFn: () => listAllocations(projectId, params),
    enabled: Boolean(projectId) && enabled,
  });
}

function useInvalidate(projectId: string) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({
      queryKey: ["projects", projectId, "budget"],
    });
    void queryClient.invalidateQueries({
      queryKey: ["projects", projectId, "dashboard"],
    });
  };
}

export function useCreateAllocation(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (body: AllocationCreateBody) =>
      createAllocation(projectId, body),
    onSuccess: invalidate,
  });
}

export function useUpdateAllocation(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: PatchedBudgetAllocation }) =>
      updateAllocation(projectId, id, body),
    onSuccess: invalidate,
  });
}
