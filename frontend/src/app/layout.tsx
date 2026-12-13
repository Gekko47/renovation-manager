import type { Metadata } from "next";
import { headers } from "next/headers";
import type { ReactNode } from "react";

import "./globals.css";

import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Renovation Manager",
  description: "Self-hosted renovation planning.",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  // Reading the proxy nonce opts pages out of static prerendering so Next
  // stamps per-request nonces on its scripts (ADR 0007 CSP nonce).
  await headers();
  return (
    <html lang="en-GB">
      <body><Providers>{children}</Providers></body>
    </html>
  );
}
