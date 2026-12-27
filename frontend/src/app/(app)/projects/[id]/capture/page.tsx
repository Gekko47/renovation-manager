"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { LoadingState } from "@/components/ui/states";
import { CapturePage } from "@/features/capture";
import { useRouteParams } from "@/lib/route-params";

function CapturePageInner({ id }: { id: string }) {
  const query = useSearchParams();
  return (
    <CapturePage
      projectId={id}
      start={{
        roomId: query.get("room") ?? undefined,
        itemId: query.get("requirement") ?? undefined,
        supplierId: query.get("supplier") ?? undefined,
      }}
    />
  );
}

export default function Page() {
  const { id } = useRouteParams();
  return (
    <Suspense fallback={<LoadingState label="Loading…" />}>
      <CapturePageInner id={id} />
    </Suspense>
  );
}
