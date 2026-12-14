"use client";

import { use } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ProjectShell } from "@/features/projects";
import { RoomDetail } from "@/features/requirements";

export default function RoomDetailPage({ params }: { params: Promise<{ id: string; roomId: string }> }) {
  const { id, roomId } = use(params);
  return (
    <AuthGuard>
      <main className="mx-auto max-w-3xl p-4 sm:p-6">
        <ProjectShell projectId={id}>
          <RoomDetail projectId={id} roomId={roomId} />
        </ProjectShell>
      </main>
    </AuthGuard>
  );
}
