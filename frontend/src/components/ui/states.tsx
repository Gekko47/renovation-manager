import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn("h-4 w-full rounded-field bg-line", className)}
    />
  );
}

export function LoadingState({
  label = "Loading…",
  rows = 3,
  className,
}: {
  label?: string;
  rows?: number;
  className?: string;
}) {
  return (
    <div role="status" className={cn("space-y-2", className)}>
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }).map((_, index) => (
        <div
          key={index}
          className="flex min-h-14 items-center gap-3 rounded-card border border-line bg-surface px-4 py-3"
        >
          <Skeleton className="h-8 w-8 shrink-0 rounded-chip" />
          <div className="flex-1 space-y-2">
            <Skeleton className="w-1/2" />
            <Skeleton className="w-1/3" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  message,
  action,
  className,
}: {
  title?: string;
  message: string;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      role="status"
      className={cn(
        "rounded-card border border-dashed border-edge bg-surface p-6 text-center",
        className,
      )}
    >
      {title ? (
        <p className="text-row-title font-semibold text-ink">{title}</p>
      ) : null}
      <p className={cn("text-secondary text-slate", title && "mt-1")}>
        {message}
      </p>
      {action ? (
        <div className="mt-4 flex justify-center">{action}</div>
      ) : null}
    </div>
  );
}

export function ErrorState({
  title = "Something went wrong",
  message,
  action,
  className,
}: {
  title?: string;
  message: string;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "rounded-card border border-danger bg-danger-tint p-4",
        className,
      )}
    >
      <p className="font-semibold text-danger">{title}</p>
      <p className="mt-1 text-secondary text-danger">{message}</p>
      {action ? <div className="mt-3">{action}</div> : null}
    </div>
  );
}
