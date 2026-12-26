"use client";

import { useRouteParams } from "@/lib/route-params";
import { ItemsList } from "@/features/requirements";

export default function RequirementsPage() {
  const { id } = useRouteParams();
  return <ItemsList projectId={id} />;
}
