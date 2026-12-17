"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { BudgetPage } from "@/features/budgets";
import { ProjectShell } from "@/features/projects";

export default function BudgetRoutePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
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
