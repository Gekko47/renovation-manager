import { cn } from "@/lib/utils";

/** How many photos still need a place, beside the Photos link. */
export function NavBadge({ count, className }: { count?: number; className?: string }) {
  if (!count) return null;
  return (
    <span
      className={cn(
        "numeric inline-flex min-w-5 items-center justify-center rounded-pill bg-rust px-1 text-caption font-semibold text-surface",
        className,
      )}
    >
      <span aria-hidden="true">{count > 99 ? "99+" : count}</span>
      <span className="sr-only">{count} without a place, </span>
    </span>
  );
}
