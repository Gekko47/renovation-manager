import type { HTMLAttributes } from "react";

import { cn } from "@/lib/utils";

type BadgeVariant = "neutral" | "blueprint" | "sage" | "rust" | "danger";

const badgeVariants: Record<BadgeVariant, string> = {
  neutral: "border-line bg-surface text-slate",
  blueprint: "border-blueprint bg-blueprint-tint text-blueprint",
  sage: "border-sage bg-sage-tint text-sage",
  rust: "border-rust bg-rust-tint text-rust",
  danger: "border-danger bg-danger-tint text-danger",
};

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

export function Badge({
  variant = "neutral",
  className,
  ...props
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-chip border px-2 py-0.5 text-caption font-medium",
        badgeVariants[variant],
        className,
      )}
      {...props}
    />
  );
}
