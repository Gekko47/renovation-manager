"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { ComparisonView } from "@/features/products";
import { ProjectShell } from "@/features/projects";

export default function RequirementComparePage() {
  const { id, reqId } = useRouteParams();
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
