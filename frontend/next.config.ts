import type { NextConfig } from "next";

// Phase 6A/6B (ADR 0048): the frontend is a static export served by Django on
// the single origin. Security headers and CSP nonces are set by Django; the
// build pipeline injects the CSP nonce placeholder into exported HTML.
//
// U1-T7: the route-less design gallery is only compiled into builds that opt
// in with NEXT_PUBLIC_DESIGN_GALLERY=1 (the e2e build). Production builds
// resolve the gallery to an empty stub so it adds no bundle or route.
const designGalleryEnabled =
  process.env.NEXT_PUBLIC_DESIGN_GALLERY === "1";

const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  ...(designGalleryEnabled
    ? {}
    : {
        turbopack: {
          resolveAlias: {
            "@/features/design-gallery":
              "./src/features/design-gallery/disabled.ts",
          },
        },
      }),
};

export default nextConfig;
