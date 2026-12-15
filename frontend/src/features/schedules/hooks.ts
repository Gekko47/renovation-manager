"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getRevision,
  issueRevision,
  listRevisions,
  type RevisionListParams,
  type ScheduleRevisionCreate,
} from "./api";

export const scheduleKeys = {
  list: (id: string, params: RevisionListParams = {}) =>
    ["projects", id, "schedule-revisions", params] as const,
  detail: (id: string, revisionId: string) =>
    ["projects", id, "schedule-revisions", revisionId] as const,
};

export function useRevisions(
  projectId: string,
  params: RevisionListParams = {},
  enabled = true,
) {
  return useQuery({
    queryKey: scheduleKeys.list(projectId, params),
    queryFn: () => listRevisions(projectId, params),
    enabled: Boolean(projectId) && enabled,
    // Poll while any revision is generating (worker renders files async).
    refetchInterval: (query) =>
      query.state.data?.results.some((r) => r.status === "generating")
        ? 3000
        : false,
  });
}

export function useRevision(
  projectId: string,
  revisionId: string,
  enabled = true,
) {
  return useQuery({
    queryKey: scheduleKeys.detail(projectId, revisionId),
    queryFn: () => getRevision(projectId, revisionId),
    enabled: Boolean(projectId) && Boolean(revisionId) && enabled,
    // Poll while the worker is generating files.
    refetchInterval: (query) =>
      query.state.data?.status === "generating" ? 3000 : false,
  });
}

export function useIssueRevision(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (args: {
      body: ScheduleRevisionCreate;
      idempotencyKey: string;
    }) => issueRevision(projectId, args.body, args.idempotencyKey),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["projects", projectId, "schedule-revisions"],
      });
    },
  });
}
