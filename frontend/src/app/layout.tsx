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
      <body>
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2 focus:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
        >
          Skip to main content
        </a>
        <Providers>
          <div id="main-content" tabIndex={-1}>
            {children}
          </div>
        </Providers>
      </body>
    </html>
  );
}
