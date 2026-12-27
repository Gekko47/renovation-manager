"use client";

import { LoadingState, MembersPage, useProject } from "@/features/projects";
import { useRouteParams } from "@/lib/route-params";

export default function ProjectMembersPage() {
  const { id } = useRouteParams();
  const { data: project } = useProject(id);
  if (!project) return <LoadingState label="Loading members…" />;
  return <MembersPage project={project} />;
}
