"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { SuppliersList } from "@/features/suppliers";

export default function SuppliersPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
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
