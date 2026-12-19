"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { CaptureFlow } from "@/features/products";
import { LoadingState } from "@/features/projects";
import { useRouteParams } from "@/lib/route-params";

function CapturePageInner({ id }: { id: string }) {
  const context = useSearchParams();
  return (
    <CaptureFlow
      projectId={id}
      initialRequirementId={context.get("requirement") ?? undefined}
      initialSupplierId={context.get("supplier") ?? undefined}
    />
  );
}

export default function CapturePage() {
  const { id } = useRouteParams();
  return (
    <Suspense fallback={<LoadingState label="Loading capture…" />}>
      <CapturePageInner id={id} />
    </Suspense>
  );
}
