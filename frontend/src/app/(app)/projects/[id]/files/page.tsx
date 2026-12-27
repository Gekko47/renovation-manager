"use client";

import { Suspense } from "react";

import { LoadingState } from "@/components/ui/states";
import { PhotosPage } from "@/features/photos";
import { useRouteParams } from "@/lib/route-params";

export default function FilesPage() {
  const { id } = useRouteParams();
  return (
    <Suspense fallback={<LoadingState label="Loading photos…" />}>
      <PhotosPage projectId={id} />
    </Suspense>
  );
}
