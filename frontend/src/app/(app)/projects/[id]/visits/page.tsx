"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { LoadingState } from "@/components/ui/states";
import { StoresHome } from "@/features/visits";
import { useRouteParams } from "@/lib/route-params";

function VisitsPageInner({ id }: { id: string }) {
  const query = useSearchParams();
  const start = {
    supplierId: query.get("supplier") ?? undefined,
    requirementId: query.get("requirement") ?? undefined,
    optionId: query.get("option") ?? undefined,
  };
  const wanted = query.has("start") || Object.values(start).some(Boolean);
  return <StoresHome projectId={id} start={wanted ? start : undefined} />;
}

export default function VisitsPage() {
  const { id } = useRouteParams();
  return (
    <Suspense fallback={<LoadingState label="Loading visits…" />}>
      <VisitsPageInner id={id} />
    </Suspense>
  );
}
