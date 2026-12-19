import type {
  HTMLAttributes,
  LiHTMLAttributes,
  ReactNode,
} from "react";

import { cn } from "@/lib/utils";

interface RowGroupProps extends HTMLAttributes<HTMLUListElement> {
  children: ReactNode;
}

/** Hairline-divided list surface (builder's schedule rows). */
export function RowGroup({
  className,
  children,
  ...props
}: RowGroupProps) {
  return (
    <ul
      className={cn(
        "divide-y divide-line overflow-hidden rounded-card border border-line bg-surface",
        className,
      )}
      {...props}
    >
      {children}
    </ul>
  );
}

interface ListRowProps extends Omit<LiHTMLAttributes<HTMLLIElement>, "title"> {
  leading?: ReactNode;
  title?: ReactNode;
  subtitle?: ReactNode;
  trailing?: ReactNode;
}

export function ListRow({
  leading,
  title,
  subtitle,
  trailing,
  children,
  className,
  ...props
}: ListRowProps) {
  return (
    <li
      className={cn(
        "flex min-h-14 items-center gap-3 px-4 py-3",
        className,
      )}
      {...props}
    >
      {leading ? <div className="shrink-0">{leading}</div> : null}
      <div className="min-w-0 flex-1">
        {title ? (
          <p className="text-row-title font-semibold text-ink">{title}</p>
        ) : null}
        {subtitle ? (
          <p className="mt-0.5 text-secondary text-slate">{subtitle}</p>
        ) : null}
        {children}
      </div>
      {trailing ? (
        <div className="flex shrink-0 items-center gap-2">{trailing}</div>
      ) : null}
    </li>
  );
}
