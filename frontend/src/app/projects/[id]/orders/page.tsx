"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { OrdersList } from "@/features/purchasing";

export default function OrdersPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <OrdersList projectId={id} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
