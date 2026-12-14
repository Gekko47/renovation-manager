"use client";

import Link from "next/link";

import { Card } from "@/components/ui/card";

import { apiErrorMessage } from "../api";
import { useProjects } from "../hooks";
import { EmptyState, ErrorState, LoadingState } from "./states";

export function ProjectsList() {
  const { data, isLoading, error } = useProjects();

  if (isLoading) return <LoadingState label="Loading your projects…" />;
  if (error) return <ErrorState message={apiErrorMessage(error, "Could not load your projects.")} />;
  if (!data || data.results.length === 0) {
    return <EmptyState message="You have no projects yet. Create your first project below." />;
  }

  return (
    <ul className="space-y-3">
      {data.results.map((project) => (
        <li key={project.id}>
          <Card>
            <h2 className="font-semibold">
              <Link className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900" href={`/projects/${project.id}`}>
                {project.name}
              </Link>
            </h2>
            <p className="mt-1 text-sm text-neutral-600">
              Status: <span className="font-medium text-neutral-900">{project.status}</span>
              {project.currency ? (
                <>
                  {" · Currency: "}
                  <span className="font-medium text-neutral-900">{project.currency}</span>
                </>
              ) : null}
              {project.price_basis ? (
                <>
                  {" · Prices: "}
                  <span className="font-medium text-neutral-900">
                    {project.price_basis === "inclusive" ? "inc. tax" : "ex. tax"}
                  </span>
                </>
              ) : null}
            </p>
            {project.description ? <p className="mt-1 text-sm text-neutral-700">{project.description}</p> : null}
          </Card>
        </li>
      ))}
    </ul>
  );
}
