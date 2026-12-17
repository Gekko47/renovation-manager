"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { CaptureFlow } from "@/features/products";
import { ProjectShell } from "@/features/projects";

export default function CapturePage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ requirement?: string; supplier?: string }>;
}) {
  const { id } = use(params);
  const context = use(searchParams);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <CaptureFlow
            projectId={id}
            initialRequirementId={context.requirement}
            initialSupplierId={context.supplier}
          />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
