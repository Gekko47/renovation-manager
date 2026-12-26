"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { matchRoute, useRouteParams } from "@/lib/route-params";
import { getMyMembership, isExternalRole } from "@/lib/project-access";
import type { ProjectDetail } from "@/features/projects";
import { Badge } from "@/components/ui/badge";
import { ApiError } from "@/lib/api/client";

import { apiErrorMessage } from "../api";
import { useProject } from "../hooks";
import { ErrorState, LoadingState, NotFoundState } from "./states";

/**
 * Pages with their own `h1`. The header already names the project there, so the
 * page starts with its own content. The other pages join this list in R5.
 */
const OWN_TITLE = new Set([
  "/projects/{id}/requirements/",
  "/projects/{id}/requirements/{reqId}/",
  "/projects/{id}/rooms/",
  "/projects/{id}/rooms/{roomId}/",
]);

/**
 * Project route-group layout (U2-T1): runs `useProject` once per project,
 * exposes the generic not-found/error states and the archived banner, and
 * never renders project chrome while `must_change_password` is handled by the
 * app-group AuthGuard.
 */
export function ProjectProvider({ children }: { children: ReactNode }) {
  const { id } = useRouteParams();
  const pathname = usePathname();
  const { data: project, isLoading, error } = useProject(id);

  if (isLoading) return <LoadingState label="Loading project…" />;
  if (error) {
    if (
      error instanceof ApiError &&
      (error.status === 404 || error.status === 403)
    ) {
      return <NotFoundState />;
    }
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load this project.")}
      />
    );
  }
  if (!project) return <NotFoundState />;

  const membership = getMyMembership(project);
  const isExternal = isExternalRole(membership?.role);
  const isArchived = project.status === "archived";
  const showProject = !OWN_TITLE.has(matchRoute(pathname ?? "/")?.pattern ?? "");

  return (
    <div className="space-y-4">
      <div className="space-y-1 empty:hidden">
        {showProject ? (
          <h1 className="text-page-title font-[650] [font-stretch:112%] text-ink">
            {project.name}
          </h1>
        ) : null}
        {isExternal ? (
          <Badge variant="blueprint">Shared with you</Badge>
        ) : null}
        {showProject && project.description ? (
          <p className="max-w-[68ch] text-secondary text-slate">
            {project.description}
          </p>
        ) : null}
        {showProject && project.address ? (
          <p className="text-secondary text-slate">{project.address}</p>
        ) : null}
        {isArchived ? (
          <p
            role="status"
            className="rounded-card border border-rust bg-rust-tint p-3 text-secondary text-rust"
          >
            This project is archived. You can still view it, but changes are
            blocked until it is restored.
          </p>
        ) : null}
      </div>
      {children}
    </div>
  );
}

export type { ProjectDetail };
