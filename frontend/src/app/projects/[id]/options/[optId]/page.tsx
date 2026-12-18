"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { OptionDetail } from "@/features/products";
import { ProjectShell } from "@/features/projects";

export default function OptionDetailPage() {
  const { id, optId } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <OptionDetail projectId={id} optionId={optId} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
