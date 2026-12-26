"use client";

import { Suspense } from "react";

import { LoadingState } from "@/components/ui/states";
import { RoomsHome } from "@/features/requirements";
import { useRouteParams } from "@/lib/route-params";

export default function RoomsPage() {
  const { id } = useRouteParams();
  return (
    <Suspense fallback={<LoadingState label="Loading rooms…" />}>
      <RoomsHome projectId={id} />
    </Suspense>
  );
}
