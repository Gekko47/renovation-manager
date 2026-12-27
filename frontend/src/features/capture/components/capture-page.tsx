"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import {
  ForbiddenState,
  getMyMembership,
  hasCapability,
  NotFoundState,
  useProject,
} from "@/features/projects";
import { apiErrorMessage } from "@/features/projects/api";
import { ApiError } from "@/lib/api/client";

import type { AddStart } from "../add-context";
import { AddForm } from "./add-form";
import { PendingUploads } from "./pending-uploads";

/** The Add form on a page of its own, for a bookmark or a home-screen shortcut. */
export function CapturePage({
  projectId,
  start,
}: {
  projectId: string;
  start: AddStart;
}) {
  const router = useRouter();
  const { showToast } = useToast();
  const [turn, setTurn] = useState(0);
  const { data: project, isLoading, error } = useProject(projectId);
  if (isLoading) return <LoadingState label="Loading…" />;
  if (error instanceof ApiError && [403, 404].includes(error.status))
    return <NotFoundState />;
  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load this project.")} />
    );
  if (!project) return <NotFoundState />;
  if (!hasCapability(getMyMembership(project), "catalog.write"))
    return <ForbiddenState message="Your role cannot add anything." />;

  return (
    <div className="max-w-xl space-y-6">
      <PageHeader title="Add" />
      <PendingUploads projectId={projectId} />
      <Card>
        <AddForm
          key={turn}
          projectId={projectId}
          start={start}
          onSaved={({ message, itemId }) => {
            showToast({ message });
            if (itemId) router.push(`/projects/${projectId}/requirements/${itemId}`);
            // An empty form for the next one.
            else setTurn(turn + 1);
          }}
        />
      </Card>
    </div>
  );
}
