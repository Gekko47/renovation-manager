import {
  cloneElement,
  isValidElement,
  type ReactElement,
} from "react";

import { Label } from "./label";
import { cn } from "@/lib/utils";

type FieldChild = ReactElement<{
  id?: string;
  "aria-describedby"?: string;
  "aria-invalid"?: boolean;
  required?: boolean;
  "aria-required"?: boolean;
}>;

interface FieldProps {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  required?: boolean;
  className?: string;
  children: FieldChild;
}

/** Labelled form field wiring hint/error text with aria-describedby. */
export function Field({
  id,
  label,
  hint,
  error,
  required = false,
  className,
  children,
}: FieldProps) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  const child = isValidElement(children)
    ? cloneElement(children, {
        id,
        "aria-describedby":
          [children.props["aria-describedby"], describedBy]
            .filter(Boolean)
            .join(" ") || undefined,
        "aria-invalid": error ? true : children.props["aria-invalid"],
        ...(required ? { required: true, "aria-required": true } : {}),
      })
    : children;

  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center gap-0.5">
        <Label htmlFor={id}>{label}</Label>
        {required ? (
          <span aria-hidden="true" className="text-danger">
            *
          </span>
        ) : null}
      </div>
      {child}
      {hint && hintId ? (
        <p id={hintId} className="text-secondary text-slate">
          {hint}
        </p>
      ) : null}
      {error && errorId ? (
        <p id={errorId} className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}
