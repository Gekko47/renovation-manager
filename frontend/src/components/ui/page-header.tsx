import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  /** An options menu; it stays beside the title on phones. */
  menu?: ReactNode;
  className?: string;
}

export function PageHeader({
  title,
  subtitle,
  actions,
  menu,
  className,
}: PageHeaderProps) {
  return (
    <header
      className={cn(
        "flex flex-wrap items-start gap-x-2 gap-y-3 sm:flex-nowrap",
        className,
      )}
    >
      <div className="min-w-0 flex-1">
        <h1 className="text-page-title font-[650] [font-stretch:112%] text-ink">
          {title}
        </h1>
        {subtitle ? (
          <p className="mt-1 max-w-[68ch] text-body text-slate">{subtitle}</p>
        ) : null}
      </div>
      {actions ? (
        <div className="order-last flex basis-full flex-wrap items-center gap-2 sm:order-none sm:basis-auto sm:flex-nowrap">
          {actions}
        </div>
      ) : null}
      {menu ? <div className="shrink-0">{menu}</div> : null}
    </header>
  );
}
