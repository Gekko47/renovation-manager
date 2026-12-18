"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { RequirementDetail } from "@/features/requirements";

export default function RequirementDetailPage() {
  const { id, reqId } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <RequirementDetail projectId={id} reqId={reqId} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
