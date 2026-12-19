"use client";

import { useRouteParams } from "@/lib/route-params";
import { DashboardSummary } from "@/features/requirements";

export default function ProjectOverviewPage() {
  const { id } = useRouteParams();
  return <DashboardSummary projectId={id} />;
}
