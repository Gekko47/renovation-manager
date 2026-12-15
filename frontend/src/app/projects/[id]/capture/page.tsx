"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { CaptureFlow } from "@/features/products";
import { ProjectShell } from "@/features/projects";

export default function CapturePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-3xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <CaptureFlow projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
