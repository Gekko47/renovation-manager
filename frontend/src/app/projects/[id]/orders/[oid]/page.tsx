"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { OrderDetail } from "@/features/purchasing";

export default function OrderDetailPage() {
  const { id, oid } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <OrderDetail projectId={id} orderId={oid} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
