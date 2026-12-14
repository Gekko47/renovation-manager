"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ComparisonView } from "@/features/products";
import { ProjectShell } from "@/features/projects";

export default function RequirementComparePage({ params }: { params: Promise<{ id: string; reqId: string }> }) {
  const { id, reqId } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-6xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <ComparisonView projectId={id} reqId={reqId} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
