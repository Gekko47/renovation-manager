"use client";

import { useRouteParams } from "@/lib/route-params";
import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { RoomDetail } from "@/features/requirements";

export default function RoomDetailPage() {
  const { id, roomId } = useRouteParams();
  return (
    <AuthGuard>
      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <RoomDetail projectId={id} roomId={roomId} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
