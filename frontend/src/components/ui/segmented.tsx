"use client";

import { cn } from "@/lib/utils";

/** A few ways to look at the same list; exactly one is on. */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: ReadonlyArray<{ value: T; label: string }>;
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex rounded-field bg-line p-1">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={cn(
            "min-h-11 flex-1 rounded-chip px-2 text-secondary text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint",
            option.value === value && "bg-surface font-semibold",
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
