import type { SelectHTMLAttributes } from "react";

import { controlClassName } from "./input";
import { cn } from "@/lib/utils";

/** Styled native select: only for short fixed lists (UX_GUIDE §4). */
export function Select({
  className,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(controlClassName, "pr-8", className)}
      {...props}
    />
  );
}
