"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { FilesLibrary } from "@/features/media";
import { ProjectShell } from "@/features/projects";

export default function FilesPage() {
  const { id } = useRouteParams();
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
