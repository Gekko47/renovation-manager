"use client";

import Link from "next/link";
import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { Card } from "@/components/ui/card";
import { getMyMembership, hasCapability, ProjectShell, useProject } from "@/features/projects";
import { DashboardSummary } from "@/features/requirements";

export default function ProjectOverviewPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <DashboardSummary projectId={id} />
          <OverviewLinks projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}

function OverviewLinks({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canManageProject = hasCapability(membership, "project.manage");
  const canViewAudit = hasCapability(membership, "audit.view");
  return (
    <Card>
      <h2 className="font-semibold">Project sections</h2>
      <ul className="mt-2 space-y-2 text-sm">
        <li>
          <Link
            className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
            href={`/projects/${projectId}/members`}
          >
            Members
          </Link>{" "}
          — see who has access to this project.
        </li>
        {canManageProject ? (
          <li>
            <Link
              className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
              href={`/projects/${projectId}/settings`}
            >
              Settings
            </Link>{" "}
            — change project details, currency and tax basis.
          </li>
        ) : null}
        {canViewAudit ? (
          <li>
            <Link
              className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
              href={`/projects/${projectId}/audit`}
            >
              Audit log
            </Link>{" "}
            — owner-only record of project changes.
          </li>
        ) : null}
      </ul>
      {!canManageProject && !canViewAudit ? (
        <p className="mt-2 text-sm text-neutral-600">
          Your role has reduced access to this project. Sections you cannot use are hidden.
        </p>
      ) : null}
    </Card>
  );
}
