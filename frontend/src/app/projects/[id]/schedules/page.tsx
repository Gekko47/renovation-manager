"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { SchedulesPage } from "@/features/schedules";
import { ProjectShell } from "@/features/projects";

export default function SchedulesRoutePage() {
  const { id } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <SchedulesPage projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
