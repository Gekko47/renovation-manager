"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import {
  apiErrorMessage,
  ErrorState,
  LoadingState,
  NotFoundState,
  ProjectSettingsForm,
  ProjectShell,
  useProject,
} from "@/features/projects";
import { CategoriesManager } from "@/features/requirements";
import { ApiError } from "@/lib/api/client";

export default function ProjectSettingsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <SettingsSection projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}

function SettingsSection({ projectId }: { projectId: string }) {
  const { data: project, isLoading, error } = useProject(projectId);
  if (isLoading) return <LoadingState label="Loading settings…" />;
  if (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 403)) return <NotFoundState />;
    return <ErrorState message={apiErrorMessage(error, "Could not load project settings.")} />;
  }
  if (!project) return <NotFoundState />;
  return (
    <div className="space-y-4">
      <ProjectSettingsForm project={project} />
      <CategoriesManager projectId={projectId} />
    </div>
  );
}
