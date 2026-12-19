"use client";

import { useRouteParams } from "@/lib/route-params";
import {
  apiErrorMessage,
  AuditEventList,
  ErrorState,
  LoadingState,
  NotFoundState,
  useProject,
} from "@/features/projects";
import { ApiError } from "@/lib/api/client";

export default function ProjectAuditPage() {
  const { id } = useRouteParams();
  return <AuditSection projectId={id} />;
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
