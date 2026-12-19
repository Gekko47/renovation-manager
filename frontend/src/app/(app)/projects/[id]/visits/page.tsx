"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { LoadingState } from "@/features/projects";
import { VisitsList } from "@/features/visits";
import { useRouteParams } from "@/lib/route-params";

function VisitsPageInner({ id }: { id: string }) {
  const searchParams = useSearchParams();
  return (
    <VisitsList
      projectId={id}
      initialSupplierId={searchParams.get("supplier") ?? undefined}
      initialOptionId={searchParams.get("option") ?? undefined}
    />
  );
}

export default function VisitsPage() {
  const { id } = useRouteParams();
  return (
    <Suspense fallback={<LoadingState label="Loading visits…" />}>
      <VisitsPageInner id={id} />
    </Suspense>
  );
}
