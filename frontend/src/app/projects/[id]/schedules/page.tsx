"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { SchedulesPage } from "@/features/schedules";
import { ProjectShell } from "@/features/projects";

export default function SchedulesRoutePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-3xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <SchedulesPage projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
