"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { SupplierDetail } from "@/features/suppliers";

export default function SupplierDetailPage() {
  const { id, sid } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <SupplierDetail projectId={id} supplierId={sid} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
