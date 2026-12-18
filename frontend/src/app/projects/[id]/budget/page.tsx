"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { BudgetPage } from "@/features/budgets";
import { ProjectShell } from "@/features/projects";

export default function BudgetRoutePage() {
  const { id } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <BudgetPage projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
