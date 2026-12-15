"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import {
  apiErrorMessage,
  ErrorState,
  ForbiddenState,
  getMyMembership,
  hasCapability,
  InvitationsList,
  InviteForm,
  LoadingState,
  MembersTable,
  NotFoundState,
  ProjectShell,
  useProject,
} from "@/features/projects";
import { ApiError } from "@/lib/api/client";

export default function ProjectMembersPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-3xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <MembersSection projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}

function MembersSection({ projectId }: { projectId: string }) {
  const { data: project, isLoading, error } = useProject(projectId);
  if (isLoading) return <LoadingState label="Loading members…" />;
  if (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 403)) return <NotFoundState />;
    return <ErrorState message={apiErrorMessage(error, "Could not load members.")} />;
  }
  if (!project) return <NotFoundState />;

  const membership = getMyMembership(project);
  const canManageMembers = hasCapability(membership, "members.manage");
  // ADR 0025: external members do not see the members page at all.
  if (membership?.role === "builder" || membership?.role === "viewer") {
    return (
      <ForbiddenState message="Members are managed by the project owner. You are viewing content shared with you." />
    );
  }

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">Members</h2>
      <MembersTable projectId={projectId} canManageMembers={canManageMembers} />
      {canManageMembers ? (
        <>
          <InviteForm projectId={projectId} />
          <InvitationsList projectId={projectId} canManageMembers={canManageMembers} />
        </>
      ) : (
        <p role="status" className="text-sm text-neutral-600">
          You can view members, but only project managers can invite or change members.
        </p>
      )}
    </div>
  );
}
