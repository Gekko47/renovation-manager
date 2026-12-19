"use client";

import { X } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { cn } from "@/lib/utils";

export interface ToastOptions {
  message: string;
  actionLabel?: string;
  onAction?: () => void;
  durationMs?: number;
}

interface ToastContextValue {
  showToast: (options: ToastOptions) => void;
  dismissToast: () => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

interface ToastProps {
  message: string;
  actionLabel?: string;
  onAction?: () => void;
  onDismiss?: () => void;
  className?: string;
}

export function Toast({
  message,
  actionLabel,
  onAction,
  onDismiss,
  className,
}: ToastProps) {
  return (
    <div
      role="status"
      className={cn(
        "pointer-events-auto flex max-w-md items-center gap-3 rounded-card border border-line bg-surface px-4 py-3 text-secondary text-ink shadow-menu motion-safe:animate-toast-in",
        className,
      )}
    >
      <span className="min-w-0 flex-1">{message}</span>
      {actionLabel && onAction ? (
        <button
          type="button"
          className="min-h-11 rounded-field px-2 font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
          onClick={onAction}
        >
          {actionLabel}
        </button>
      ) : null}
      {onDismiss ? (
        <button
          type="button"
          aria-label="Dismiss notification"
          className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-field text-slate hover:bg-blueprint-tint hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
          onClick={onDismiss}
        >
          <X aria-hidden="true" className="h-4 w-4" strokeWidth={1.75} />
        </button>
      ) : null}
    </div>
  );
}

export function ToastProvider({
  children,
  defaultDurationMs = 5000,
}: {
  children: ReactNode;
  defaultDurationMs?: number;
}) {
  const [current, setCurrent] = useState<
    (ToastOptions & { id: number }) | null
  >(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const dismissToast = useCallback(() => {
    clearTimer();
    setCurrent(null);
  }, [clearTimer]);

  const showToast = useCallback(
    (options: ToastOptions) => {
      clearTimer();
      setCurrent({ ...options, id: Date.now() });
      timerRef.current = setTimeout(
        () => {
          setCurrent(null);
          timerRef.current = null;
        },
        options.durationMs ?? defaultDurationMs,
      );
    },
    [clearTimer, defaultDurationMs],
  );

  useEffect(() => clearTimer, [clearTimer]);

  return (
    <ToastContext.Provider value={{ showToast, dismissToast }}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="true"
        className="pointer-events-none fixed inset-x-0 bottom-[calc(4rem+env(safe-area-inset-bottom))] z-50 flex justify-center px-4 md:bottom-6"
      >
        {current ? (
          <Toast
            key={current.id}
            message={current.message}
            actionLabel={current.actionLabel}
            onAction={
              current.onAction
                ? () => {
                    current.onAction?.();
                    dismissToast();
                  }
                : undefined
            }
            onDismiss={dismissToast}
          />
        ) : null}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error("useToast must be used inside a ToastProvider.");
  }
  return context;
}
