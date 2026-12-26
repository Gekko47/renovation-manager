"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";

import { useMe, type Me } from "@/components/auth-guard";
import { ErrorState } from "@/components/ui/states";
import {
  fetchProjectList,
  navigationProjectKeys,
  type ProjectListResponse,
} from "@/features/navigation/api";
import { useOpenProject } from "@/features/navigation/hooks";
import { readPreferences } from "@/features/navigation/storage";
import { ApiError } from "@/lib/api/client";

export type HomeTarget =
  | { kind: "route"; href: string }
  | { kind: "project"; projectId: string };

/**
 * Pure `/` target (Q-04): signed out → `/login`; forced password change first;
 * exactly one active project opens directly unless that preference is off;
 * otherwise the project list. Null while something is still loading.
 */
export function homeRedirectTarget({
  data,
  isLoading,
  error,
  projects,
  projectsFailed = false,
  openOnlyProject = true,
}: {
  data?: Me | null;
  isLoading: boolean;
  error?: unknown;
  projects?: ProjectListResponse;
  projectsFailed?: boolean;
  openOnlyProject?: boolean;
}): HomeTarget | null {
  if (isLoading) return null;
  if (!data) {
    return error instanceof ApiError && error.status === 401
      ? { kind: "route", href: "/login" }
      : null;
  }
  if (data.must_change_password) {
    return { kind: "route", href: "/change-password" };
  }
  if (openOnlyProject && !projectsFailed) {
    if (!projects) return null;
    const active = projects.results.filter(
      (project) => project.status !== "archived",
    );
    if (projects.count === projects.results.length && active.length === 1) {
      return { kind: "project", projectId: active[0].id };
    }
  }
  return { kind: "route", href: "/projects" };
}

/** Client-side auth-aware landing at `/` (static export friendly). */
export function HomeRedirect() {
  const router = useRouter();
  const { data: me, isLoading, error } = useMe();
  const openOnlyProject = readPreferences(me?.id).openOnlyProject ?? true;
  const projects = useQuery({
    queryKey: navigationProjectKeys.list,
    queryFn: fetchProjectList,
    enabled: Boolean(me && !me.must_change_password && openOnlyProject),
  });
  const openProject = useOpenProject(me?.id, { replace: true });
  const target = homeRedirectTarget({
    data: me,
    isLoading,
    error,
    projects: projects.data,
    projectsFailed: projects.isError,
    openOnlyProject,
  });
  const started = useRef(false);

  useEffect(() => {
    if (!target || started.current) return;
    started.current = true;
    if (target.kind === "project") void openProject(target.projectId);
    else router.replace(target.href);
  }, [openProject, router, target]);

  const hardError =
    Boolean(error) &&
    !(error instanceof ApiError && error.status === 401);

  return (
    <main
      id="main-content"
      tabIndex={-1}
      className="mx-auto flex min-h-screen max-w-md flex-col justify-center p-4 focus:outline-none"
    >
      {hardError ? (
        <ErrorState message="Could not check your session. Reload the page to try again." />
      ) : (
        <p role="status" className="text-secondary text-slate">
          Redirecting…
        </p>
      )}
    </main>
  );
}
