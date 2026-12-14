"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { RequirementDetail } from "@/features/requirements";

export default function RequirementDetailPage({ params }: { params: Promise<{ id: string; reqId: string }> }) {
  const { id, reqId } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-3xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <RequirementDetail projectId={id} reqId={reqId} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
