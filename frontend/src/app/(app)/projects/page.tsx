"use client";

import { Suspense } from "react";

import { LoadingState } from "@/components/ui/states";
import { ProjectsHome } from "@/features/start";

export default function ProjectsPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading your projects…" />}>
      <ProjectsHome />
    </Suspense>
  );
}
