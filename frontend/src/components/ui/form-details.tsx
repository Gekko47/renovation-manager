import type { ReactNode } from "react";

/** Optional fields of a form, one tap away. Opens by itself to show an error. */
export function FormDetails({
  summary,
  open = false,
  children,
}: {
  summary: string;
  open?: boolean;
  children: ReactNode;
}) {
  return (
    <details open={open || undefined}>
      <summary className="inline-flex min-h-11 cursor-pointer items-center text-secondary font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint">
        {summary}
      </summary>
      <div className="space-y-4 pt-2">{children}</div>
    </details>
  );
}
