"use client";

import { cva, type VariantProps } from "class-variance-authority";
import { forwardRef, type ComponentPropsWithRef } from "react";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-field text-sm font-medium transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface disabled:pointer-events-none disabled:opacity-50 motion-reduce:transition-none",
  {
    variants: {
      variant: {
        primary: "bg-blueprint text-surface hover:bg-blueprint-hover",
        add: "rounded-full bg-tape text-ink hover:bg-tape-hover",
        secondary: "border border-edge bg-surface text-ink hover:bg-plaster",
        ghost: "text-ink hover:bg-blueprint-tint",
        destructive: "bg-danger text-surface hover:opacity-90",
        // Legacy aliases kept until U8 removes old call sites.
        default: "bg-blueprint text-surface hover:bg-blueprint-hover",
        outline: "border border-edge bg-surface text-ink hover:bg-plaster",
      },
      size: {
        default: "h-11 min-h-11 px-4",
        compact: "h-11 min-h-11 px-3 text-sm md:h-9 md:min-h-9",
        sm: "h-11 min-h-11 px-3 text-sm md:h-9 md:min-h-9",
      },
      iconOnly: {
        true: "px-0",
        false: "",
      },
    },
    compoundVariants: [
      { iconOnly: true, size: "default", class: "w-11" },
      { iconOnly: true, size: "compact", class: "w-11 md:w-9" },
      { iconOnly: true, size: "sm", class: "w-11 md:w-9" },
    ],
    defaultVariants: { variant: "primary", size: "default", iconOnly: false },
  },
);

type NativeButtonProps = ComponentPropsWithRef<"button">;
type ButtonVariantProps = Omit<VariantProps<typeof buttonVariants>, "iconOnly">;

type ButtonBaseProps = Omit<NativeButtonProps, "aria-label"> &
  ButtonVariantProps & {
    iconOnly?: boolean;
    "aria-label"?: string;
  };

export type ButtonProps = ButtonBaseProps &
  (
    | { iconOnly: true; "aria-label": string }
    | { iconOnly?: false; "aria-label"?: string }
  );

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  function Button(
    {
      className,
      variant,
      size,
      iconOnly = false,
      type = "button",
      "aria-label": ariaLabel,
      ...props
    },
    ref,
  ) {
    if (process.env.NODE_ENV !== "production" && iconOnly && !ariaLabel) {
      console.warn("Button with iconOnly requires an accessible aria-label.");
    }
    return (
      <button
        ref={ref}
        type={type}
        aria-label={ariaLabel}
        className={cn(buttonVariants({ variant, size, iconOnly }), className)}
        {...props}
      />
    );
  },
);
