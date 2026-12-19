"use client";

import { useRouteParams } from "@/lib/route-params";
import { SchedulesPage } from "@/features/schedules";

export default function SchedulesRoutePage() {
  const { id } = useRouteParams();
  return <SchedulesPage projectId={id} />;
}
