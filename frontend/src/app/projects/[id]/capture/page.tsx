"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { CaptureFlow } from "@/features/products";
import { LoadingState, ProjectShell } from "@/features/projects";
import { useRouteParams } from "@/lib/route-params";

function CapturePageInner({ id }: { id: string }) {
  const context = useSearchParams();
  return (
    <CaptureFlow
      projectId={id}
      initialRequirementId={context.get("requirement") ?? undefined}
      initialSupplierId={context.get("supplier") ?? undefined}
    />
  );
}

export default function CapturePage() {
  const { id } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <Suspense fallback={<LoadingState label="Loading capture…" />}>
            <CapturePageInner id={id} />
          </Suspense>
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
