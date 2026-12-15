"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { OrderDetail } from "@/features/purchasing";

export default function OrderDetailPage({
  params,
}: {
  params: Promise<{ id: string; oid: string }>;
}) {
  const { id, oid } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-3xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <OrderDetail projectId={id} orderId={oid} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
