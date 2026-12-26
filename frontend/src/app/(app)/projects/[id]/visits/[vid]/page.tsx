"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { LoadingState } from "@/components/ui/states";
import { VisitSession } from "@/features/visits";
import { useRouteParams } from "@/lib/route-params";

function VisitPageInner({ id, vid }: { id: string; vid: string }) {
  const query = useSearchParams();
  return <VisitSession projectId={id} visitId={vid} addProduct={query.has("add")} />;
}

export default function VisitPage() {
  const { id, vid } = useRouteParams();
  return (
    <Suspense fallback={<LoadingState label="Loading visit…" />}>
      <VisitPageInner id={id} vid={vid} />
    </Suspense>
  );
}
