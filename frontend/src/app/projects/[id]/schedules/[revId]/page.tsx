"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { ScheduleDetail } from "@/features/schedules";
import { ProjectShell } from "@/features/projects";

export default function ScheduleDetailRoutePage() {
  const { id, revId } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <ScheduleDetail projectId={id} revisionId={revId} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
