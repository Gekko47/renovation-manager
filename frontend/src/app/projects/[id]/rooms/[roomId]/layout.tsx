import type { ReactNode } from "react";

// Phase 6A (ADR 0048): static export placeholder for this dynamic segment.
// Real route params are parsed from the browser pathname by useRouteParams().
export function generateStaticParams() {
  return [{ roomId: "_" }];
}

export default function SegmentLayout({ children }: { children: ReactNode }) {
  return children;
}
