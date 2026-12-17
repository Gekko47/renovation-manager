"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { SupplierDetail } from "@/features/suppliers";

export default function SupplierDetailPage({ params }: { params: Promise<{ id: string; sid: string }> }) {
  const { id, sid } = use(params);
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
