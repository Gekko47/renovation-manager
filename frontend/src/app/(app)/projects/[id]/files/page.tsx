"use client";

import { useRouteParams } from "@/lib/route-params";
import { FilesLibrary } from "@/features/media";

export default function FilesPage() {
  const { id } = useRouteParams();
  return <FilesLibrary projectId={id} />;
}
