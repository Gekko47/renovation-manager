"use client";

import { Suspense } from "react";

import { LoadingState } from "@/components/ui/states";
import { ItemsList } from "@/features/requirements";
import { useRouteParams } from "@/lib/route-params";

export default function RequirementsPage() {
  const { id } = useRouteParams();
  return (
    <Suspense fallback={<LoadingState label="Loading items…" />}>
      <ItemsList projectId={id} />
    </Suspense>
  );
}
