"use client";

import { useRouteParams } from "@/lib/route-params";
import { ScheduleDetail } from "@/features/schedules";

export default function ScheduleDetailRoutePage() {
  const { id, revId } = useRouteParams();
  return <ScheduleDetail projectId={id} revisionId={revId} />;
}
