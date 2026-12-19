import type { InputHTMLAttributes } from "react";

import { cn } from "@/lib/utils";

export const controlClassName =
  "flex h-11 min-h-11 w-full rounded-field border border-edge bg-surface px-3 py-2 text-base text-ink placeholder:text-slate focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface disabled:cursor-not-allowed disabled:bg-plaster disabled:opacity-60 aria-[invalid=true]:border-danger";

export function Input({
  className,
  ...props
}: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn(controlClassName, className)} {...props} />;
}
