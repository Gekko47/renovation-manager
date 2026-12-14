"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { OptionDetail } from "@/features/products";
import { ProjectShell } from "@/features/projects";

export default function OptionDetailPage({ params }: { params: Promise<{ id: string; optId: string }> }) {
  const { id, optId } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-3xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <OptionDetail projectId={id} optionId={optId} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
