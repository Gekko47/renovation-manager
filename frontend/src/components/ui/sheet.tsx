"use client";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useRef, type ReactElement, type ReactNode } from "react";

import { cn } from "@/lib/utils";

export interface SheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  trigger?: ReactElement;
  title: string;
  description?: string;
  children?: ReactNode;
  footer?: ReactNode;
  className?: string;
  showCloseButton?: boolean;
  closeLabel?: string;
  onOpenAutoFocus?: (event: Event) => void;
  onCloseAutoFocus?: (event: Event) => void;
}

/**
 * Radix dialog styled as a bottom sheet under 768px and a centred dialog from
 * 768px. Keeps focus trap, Escape, scroll lock and focus return.
 */
export function Sheet({
  open,
  onOpenChange,
  trigger,
  title,
  description,
  children,
  footer,
  className,
  showCloseButton = true,
  closeLabel = "Close",
  onOpenAutoFocus,
  onCloseAutoFocus,
}: SheetProps) {
  // Radix returns focus to its own trigger only; most sheets open from elsewhere.
  const opener = useRef<Element | null>(null);
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      {trigger ? (
        <DialogPrimitive.Trigger asChild>{trigger}</DialogPrimitive.Trigger>
      ) : null}
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-ink/40 motion-safe:animate-menu-in" />
        <DialogPrimitive.Content
          data-variant="sheet"
          onOpenAutoFocus={(event) => {
            opener.current = document.activeElement;
            onOpenAutoFocus?.(event);
          }}
          onCloseAutoFocus={(event) => {
            onCloseAutoFocus?.(event);
            const element = opener.current;
            if (trigger || event.defaultPrevented) return;
            if (!(element instanceof HTMLElement) || !element.isConnected) return;
            event.preventDefault();
            element.focus();
          }}
          className={cn(
            "fixed inset-x-0 bottom-0 z-50 max-h-[90dvh] w-full overflow-y-auto rounded-t-sheet border-t border-line bg-surface p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] shadow-sheet focus:outline-none motion-safe:animate-sheet-in md:inset-x-auto md:bottom-auto md:left-1/2 md:top-1/2 md:w-[min(32rem,calc(100%-2rem))] md:-translate-x-1/2 md:-translate-y-1/2 md:rounded-card md:border md:border-line",
            className,
          )}
        >
          <DialogPrimitive.Title className="pr-10 text-section-title font-[620] [font-stretch:106%] text-ink">
            {title}
          </DialogPrimitive.Title>
          <DialogPrimitive.Description
            className={
              description ? "mt-1 text-secondary text-slate" : "sr-only"
            }
          >
            {description ?? title}
          </DialogPrimitive.Description>
          {children ? <div className="mt-4">{children}</div> : null}
          {footer ? (
            <div className="sticky bottom-0 mt-5 flex flex-wrap justify-end gap-2 bg-surface pt-2">
              {footer}
            </div>
          ) : null}
          {showCloseButton ? (
            <DialogPrimitive.Close
              aria-label={closeLabel}
              className="absolute right-3 top-3 inline-flex h-11 w-11 items-center justify-center rounded-field text-slate hover:bg-blueprint-tint hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
            >
              <X aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
            </DialogPrimitive.Close>
          ) : null}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
