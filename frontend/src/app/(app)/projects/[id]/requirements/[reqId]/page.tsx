"use client";

import { useRouteParams } from "@/lib/route-params";
import { ItemDetail } from "@/features/requirements";

export default function RequirementDetailPage() {
  const { id, reqId } = useRouteParams();
  return <ItemDetail projectId={id} reqId={reqId} />;
}
