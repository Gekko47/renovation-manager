"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { VisitDetail } from "@/features/visits";

export default function VisitDetailPage() {
  const { id, vid } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <VisitDetail projectId={id} visitId={vid} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
