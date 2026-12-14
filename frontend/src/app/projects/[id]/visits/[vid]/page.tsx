"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { VisitDetail } from "@/features/visits";

export default function VisitDetailPage({ params }: { params: Promise<{ id: string; vid: string }> }) {
  const { id, vid } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-3xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <VisitDetail projectId={id} visitId={vid} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
