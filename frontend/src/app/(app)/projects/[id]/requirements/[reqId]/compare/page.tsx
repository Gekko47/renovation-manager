"use client";

import { useRouteParams } from "@/lib/route-params";
import { ComparisonView } from "@/features/products";

export default function RequirementComparePage() {
  const { id, reqId } = useRouteParams();
  return <ComparisonView projectId={id} reqId={reqId} />;
}
