import type { TextareaHTMLAttributes } from "react";

import { controlClassName } from "./input";
import { cn } from "@/lib/utils";

export function Textarea({
  className,
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(controlClassName, "h-auto min-h-24 py-2", className)}
      {...props}
    />
  );
}
