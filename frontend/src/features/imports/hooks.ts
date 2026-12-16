"use client";

import { useMutation, useQuery } from "@tanstack/react-query";

import { createImportJob, getImportJob, type ImportJobCreate } from "./api";
import { IMPORT_POLL_INTERVAL_MS } from "./schemas";

export const importKeys = {
  job: (projectId: string, jobId: string) => ["projects", projectId, "imports", jobId] as const,
};

export function useCreateImportJob(projectId: string) {
  return useMutation({
    mutationFn: (body: ImportJobCreate) => createImportJob(projectId, body),
  });
}

export function useImportJob(projectId: string, jobId: string | null) {
  return useQuery({
    queryKey: importKeys.job(projectId, jobId ?? ""),
    queryFn: () => {
      if (!jobId) throw new Error("import job id is required");
      return getImportJob(projectId, jobId);
    },
    enabled: Boolean(projectId) && Boolean(jobId),
    // Poll while the worker is fetching/extracting; stop on terminal states or
    // when the latest poll errored (cached pending/running data must not keep
    // the interval alive after a 404/5xx).
    refetchInterval: (query) => {
      if (query.state.status === "error") return false;
      const status = query.state.data?.status;
      return status === "pending" || status === "running" ? IMPORT_POLL_INTERVAL_MS : false;
    },
  });
}
