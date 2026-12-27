"use client";

import { PageHeader } from "@/components/ui/page-header";
import {
  LoadingState,
  ProjectDangerZone,
  ProjectExportCard,
  ProjectSettingsForm,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { CategoriesManager } from "@/features/requirements";
import { useRouteParams } from "@/lib/route-params";

export default function ProjectSettingsPage() {
  const { id } = useRouteParams();
  const { data: project } = useProject(id);
  if (!project) return <LoadingState label="Loading settings…" />;
  const canManage = hasCapability(getMyMembership(project), "project.manage");
  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title="Project settings" />
      {canManage ? (
        <ProjectSettingsForm project={project} />
      ) : (
        <p className="text-secondary text-slate">
          Only an owner can change the project settings.
        </p>
      )}
      <CategoriesManager projectId={id} />
      <ProjectExportCard project={project} />
      <ProjectDangerZone project={project} />
    </div>
  );
}
