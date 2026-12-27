"use client";

import { PageHeader } from "@/components/ui/page-header";
import { AuditEventList, LoadingState, useProject } from "@/features/projects";
import { useRouteParams } from "@/lib/route-params";

export default function ProjectAuditPage() {
  const { id } = useRouteParams();
  const { data: project } = useProject(id);
  if (!project) return <LoadingState label="Loading audit log…" />;
  return (
    <div className="space-y-6">
      <PageHeader title="Audit log" subtitle="Who changed what, and when." />
      <AuditEventList project={project} />
    </div>
  );
}
