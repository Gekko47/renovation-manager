import type { NextConfig } from "next";

// Phase 6A/6B (ADR 0048): the frontend is a static export served by Django on
// the single origin. Security headers and CSP nonces are set by Django; the
// build pipeline injects the CSP nonce placeholder into exported HTML.
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
};

export default nextConfig;
