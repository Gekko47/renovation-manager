import { ChevronRight } from "lucide-react";
import type { DetailsHTMLAttributes, ReactNode } from "react";

import { cn } from "@/lib/utils";

interface DisclosureProps
  extends Omit<DetailsHTMLAttributes<HTMLDetailsElement>, "title"> {
  title: string;
  count?: number;
  children: ReactNode;
}

/** Native details/summary: secondary content stays one tap away. */
export function Disclosure({
  title,
  count,
  className,
  children,
  ...props
}: DisclosureProps) {
  return (
    <details
      className={cn(
        "group rounded-card border border-line bg-surface",
        className,
      )}
      {...props}
    >
      <summary className="flex min-h-14 cursor-pointer list-none items-center gap-2 rounded-card px-4 text-row-title font-semibold text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint [&::-webkit-details-marker]:hidden">
        <ChevronRight
          aria-hidden="true"
          className="h-5 w-5 shrink-0 text-slate transition-transform duration-150 group-open:rotate-90 motion-reduce:transition-none"
          strokeWidth={1.75}
        />
        <h2>
          {title}
          {count !== undefined ? (
            <span className="numeric font-normal text-slate"> ({count})</span>
          ) : null}
        </h2>
      </summary>
      <div className="space-y-4 border-t border-line p-4">{children}</div>
    </details>
  );
}
