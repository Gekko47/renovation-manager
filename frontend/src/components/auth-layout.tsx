import type { ReactNode } from "react";

import { SourceLink } from "@/components/source-link";
import { Card } from "@/components/ui/card";

/** Shell-free layout for sign-in, MFA, reset, invitation and change password. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main
      id="main-content"
      tabIndex={-1}
      className="flex min-h-dvh flex-col items-center justify-center gap-6 bg-plaster px-page py-10 focus:outline-none"
    >
      <p className="text-section-title font-[650] [font-stretch:112%] text-blueprint">
        Renovation Manager
      </p>
      <div className="w-full max-w-md">{children}</div>
      <SourceLink />
    </main>
  );
}

/** The one card on every auth page: a title, a line of help, then the form. */
export function AuthCard({
  title,
  help,
  children,
}: {
  title: string;
  help?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <Card className="sm:p-7">
      <h1 className="text-page-title font-[650] [font-stretch:112%] text-ink">
        {title}
      </h1>
      {help ? <p className="mt-2 text-body text-slate">{help}</p> : null}
      {children ? <div className="mt-6">{children}</div> : null}
    </Card>
  );
}

export const authLinkClassName =
  "inline-flex min-h-11 items-center rounded-sm text-secondary font-medium text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint";
