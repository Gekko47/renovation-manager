"use client";

import { useRouteParams } from "@/lib/route-params";
import { RoomsList } from "@/features/requirements";

export default function RoomsPage() {
  const { id } = useRouteParams();
  return <RoomsList projectId={id} />;
}
