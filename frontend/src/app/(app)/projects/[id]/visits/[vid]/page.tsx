"use client";

import { useRouteParams } from "@/lib/route-params";
import { VisitDetail } from "@/features/visits";

export default function VisitDetailPage() {
  const { id, vid } = useRouteParams();
  return <VisitDetail projectId={id} visitId={vid} />;
}
