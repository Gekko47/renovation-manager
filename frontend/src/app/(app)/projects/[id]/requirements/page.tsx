"use client";

import { useRouteParams } from "@/lib/route-params";
import { RequirementsList } from "@/features/requirements";

export default function RequirementsPage() {
  const { id } = useRouteParams();
  return <RequirementsList projectId={id} />;
}
