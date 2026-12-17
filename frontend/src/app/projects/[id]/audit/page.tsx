"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import {
  apiErrorMessage,
  AuditEventList,
  ErrorState,
  LoadingState,
  NotFoundState,
  ProjectShell,
  useProject,
} from "@/features/projects";
import { ApiError } from "@/lib/api/client";

export default function ProjectAuditPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <AuditSection projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}

function AuditSection({ projectId }: { projectId: string }) {
  const { data: project, isLoading, error } = useProject(projectId);
  if (isLoading) return <LoadingState label="Loading audit log…" />;
  if (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 403)) return <NotFoundState />;
    return <ErrorState message={apiErrorMessage(error, "Could not load the audit log.")} />;
  }
  if (!project) return <NotFoundState />;
  return (
    <div className="space-y-3">
      <h2 className="text-xl font-semibold">Audit log</h2>
      <AuditEventList project={project} />
    </div>
  );
}
