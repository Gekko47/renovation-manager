"use client";

import { useRouteParams } from "@/lib/route-params";
import { RoomWorkspace } from "@/features/requirements";

export default function RoomDetailPage() {
  const { id, roomId } = useRouteParams();
  return <RoomWorkspace projectId={id} roomId={roomId} />;
}
