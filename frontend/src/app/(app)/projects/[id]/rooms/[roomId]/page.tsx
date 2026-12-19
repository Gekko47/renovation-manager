"use client";

import { useRouteParams } from "@/lib/route-params";
import { RoomDetail } from "@/features/requirements";

export default function RoomDetailPage() {
  const { id, roomId } = useRouteParams();
  return <RoomDetail projectId={id} roomId={roomId} />;
}
