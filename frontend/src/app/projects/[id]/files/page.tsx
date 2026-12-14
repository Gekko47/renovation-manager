"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { FilesLibrary } from "@/features/media";
import { ProjectShell } from "@/features/projects";

export default function FilesPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-5xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <FilesLibrary projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
