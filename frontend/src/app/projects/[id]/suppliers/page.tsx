"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { SuppliersList } from "@/features/suppliers";

export default function SuppliersPage() {
  const { id } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <SuppliersList projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
