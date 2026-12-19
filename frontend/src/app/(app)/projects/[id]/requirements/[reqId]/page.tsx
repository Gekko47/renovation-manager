"use client";

import { useRouteParams } from "@/lib/route-params";
import { RequirementDetail } from "@/features/requirements";

export default function RequirementDetailPage() {
  const { id, reqId } = useRouteParams();
  return <RequirementDetail projectId={id} reqId={reqId} />;
}
