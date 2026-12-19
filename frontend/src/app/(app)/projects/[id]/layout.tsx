import type { ReactNode } from "react";

import { ProjectProvider } from "@/features/projects";

// Phase 6A (ADR 0048) static-export placeholder for this dynamic segment.
// Real route params are parsed from the browser pathname by useRouteParams().
export function generateStaticParams() {
  return [{ id: "_" }];
}

export default function ProjectSegmentLayout({
  children,
}: {
  children: ReactNode;
}) {
  return <ProjectProvider>{children}</ProjectProvider>;
}
