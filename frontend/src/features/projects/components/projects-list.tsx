"use client";

import { Card } from "@/components/ui/card";
import { ProjectEntryLink } from "@/features/navigation";

import { apiErrorMessage } from "../api";
import { useProjects } from "../hooks";
import { EmptyState, ErrorState, LoadingState } from "./states";

export function ProjectsList() {
  const { data, isLoading, error } = useProjects();

  if (isLoading) return <LoadingState label="Loading your projects…" />;
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load your projects.")}
      />
    );
  if (!data || data.results.length === 0) {
    return (
      <EmptyState message="You have no projects yet. Create your first project below." />
    );
  }

  return (
    <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {data.results.map((project) => (
        <li key={project.id}>
          <Card className="h-full transition-colors duration-150 hover:border-blueprint motion-reduce:transition-none">
            <h2 className="text-row-title font-semibold">
              <ProjectEntryLink
                projectId={project.id}
                className="rounded-sm text-ink underline decoration-line underline-offset-4 hover:decoration-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
              >
                {project.name}
              </ProjectEntryLink>
            </h2>
            <p className="mt-1 text-secondary text-slate">
              Status:{" "}
              <span className="font-medium text-ink">{project.status}</span>
              {project.currency ? (
                <>
                  {" / "}
                  <span className="font-medium text-ink">
                    {project.currency}
                  </span>
                </>
              ) : null}
              {project.price_basis ? (
                <>
                  {" / "}
                  <span className="font-medium text-ink">
                    {project.price_basis === "inclusive"
                      ? "inc. tax"
                      : "ex. tax"}
                  </span>
                </>
              ) : null}
            </p>
            {project.description ? (
              <p className="mt-1 text-secondary text-slate">
                {project.description}
              </p>
            ) : null}
          </Card>
        </li>
      ))}
    </ul>
  );
}
