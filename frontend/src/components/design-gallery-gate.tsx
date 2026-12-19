"use client";

import { useEffect, useState, type ComponentType, type ReactNode } from "react";

export function isDesignGalleryEnabled(): boolean {
  return process.env.NEXT_PUBLIC_DESIGN_GALLERY === "1";
}

export function isDesignGalleryRequested(search: string): boolean {
  return new URLSearchParams(search).get("design-gallery") === "1";
}

/**
 * Route-less U1 design gallery: renders only in builds that set
 * NEXT_PUBLIC_DESIGN_GALLERY=1 and only at the existing `/` path with
 * `?design-gallery=1`. No production route or route-table entry is added.
 * Production builds alias the gallery import to an empty stub (next.config.ts)
 * so the gallery code is not shipped.
 */
export function DesignGalleryGate({ children }: { children: ReactNode }) {
  const [Gallery, setGallery] = useState<ComponentType | null>(null);

  useEffect(() => {
    if (!isDesignGalleryEnabled()) return;
    if (!isDesignGalleryRequested(window.location.search)) return;
    let cancelled = false;
    void import("@/features/design-gallery").then((module) => {
      if (!cancelled) setGallery(() => module.DesignGallery);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (Gallery) return <Gallery />;
  return <>{children}</>;
}
