"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { apiErrorMessage } from "@/features/projects/api";
import { ApiError } from "@/lib/api/client";

import {
  addQueued,
  clearQueued,
  listQueued,
  MAX_AGE_MS,
  putQueued,
  removeQueued,
  type QueuedCapture,
} from "./queue-store";
import { isTemporary, sendCapture, type Capture } from "./send";

const FIRST_RETRY_MS = 5_000;
const LONGEST_RETRY_MS = 5 * 60_000;

export function retryDelay(attempts: number): number {
  return Math.min(FIRST_RETRY_MS * 2 ** Math.max(0, attempts - 1), LONGEST_RETRY_MS);
}

interface CaptureQueue {
  items: QueuedCapture[];
  sendingId: string | null;
  /** Keep a capture whose upload failed. Rejects when the device is full. */
  add: (capture: Capture, problem?: string | null) => Promise<void>;
  retry: (id: string) => Promise<void>;
  discard: (id: string) => Promise<void>;
  /** Remove everything this user still has waiting (sign-out). */
  clear: () => Promise<void>;
}

const CaptureQueueContext = createContext<CaptureQueue>({
  items: [],
  sendingId: null,
  add: () => Promise.reject(new Error("This page cannot keep unsent products.")),
  retry: async () => {},
  discard: async () => {},
  clear: async () => {},
});

export function useCaptureQueue(): CaptureQueue {
  return useContext(CaptureQueueContext);
}

/** One tab sends at a time where the browser supports locks. */
async function withTabLock(work: () => Promise<void>): Promise<void> {
  if (typeof navigator === "undefined" || !navigator.locks) return work();
  await navigator.locks.request(
    "renovation-manager-capture-sync",
    { ifAvailable: true },
    async (lock) => {
      if (lock) await work();
    },
  );
}

/**
 * Uploads waiting captures while the app is open and visible. Only products
 * the user pressed Save on ever get here, and only for the signed-in user.
 */
export function CaptureQueueProvider({
  userId,
  children,
}: {
  userId: string | null;
  children: ReactNode;
}) {
  const queryClient = useQueryClient();
  const [items, setItems] = useState<QueuedCapture[]>([]);
  const [sendingId, setSendingId] = useState<string | null>(null);
  const running = useRef(false);
  const currentUser = useRef(userId);

  const refresh = useCallback(async () => {
    if (!userId) return;
    const next = await listQueued(userId).catch(() => []);
    if (currentUser.current === userId) setItems(next);
  }, [userId]);

  const sendOne = useCallback(
    async (item: QueuedCapture): Promise<"next" | "stop"> => {
      let current = item;
      setSendingId(item.id);
      try {
        await sendCapture(item.capture, {
          onStep: async (capture) => {
            if (currentUser.current !== item.userId) throw new Error("Signed out.");
            current = { ...current, capture };
            await putQueued(current);
          },
        });
        await removeQueued(item.id);
        void queryClient.invalidateQueries({ queryKey: ["projects", item.projectId] });
        return "next";
      } catch (error) {
        if (currentUser.current !== item.userId) return "stop";
        const signedOut = error instanceof ApiError && error.status === 401;
        const temporary = isTemporary(error);
        const attempts = current.attempts + 1;
        await putQueued({
          ...current,
          attempts,
          nextAttemptAt: Date.now() + retryDelay(attempts),
          problem: signedOut
            ? "Sign in again to upload this."
            : temporary
              ? null
              : apiErrorMessage(error, "The server did not accept this product."),
        });
        return temporary || signedOut ? "stop" : "next";
      } finally {
        setSendingId(null);
      }
    },
    [queryClient],
  );

  const sync = useCallback(async () => {
    if (!userId || running.current) return;
    if (navigator.onLine === false || document.visibilityState === "hidden") return;
    running.current = true;
    try {
      await withTabLock(async () => {
        for (const item of await listQueued(userId)) {
          if (item.problem || item.nextAttemptAt > Date.now()) continue;
          if (Date.now() - item.createdAt > MAX_AGE_MS) {
            await putQueued({
              ...item,
              problem:
                "Waiting for more than 7 days. Check that it is not saved already, then retry or discard it.",
            });
            continue;
          }
          if ((await sendOne(item)) === "stop") break;
        }
      });
    } catch {
      // Storage is unavailable; the next trigger tries again.
    } finally {
      running.current = false;
      await refresh();
    }
  }, [refresh, sendOne, userId]);

  useEffect(() => {
    currentUser.current = userId;
    // A new sign-in may retry what the old session could not send.
    const start = async () => {
      if (!userId) return;
      for (const item of await listQueued(userId).catch(() => [])) {
        if (item.problem?.startsWith("Sign in again")) {
          await putQueued({ ...item, problem: null, nextAttemptAt: 0 });
        }
      }
      await refresh();
      await sync();
    };
    void start();
    const wake = () => void sync();
    window.addEventListener("online", wake);
    document.addEventListener("visibilitychange", wake);
    return () => {
      currentUser.current = null;
      window.removeEventListener("online", wake);
      document.removeEventListener("visibilitychange", wake);
    };
  }, [refresh, sync, userId]);

  // Wake up for the earliest retry that is due.
  useEffect(() => {
    const due = items.filter((item) => !item.problem).map((item) => item.nextAttemptAt);
    if (due.length === 0) return;
    const timer = setTimeout(
      () => void sync(),
      Math.max(1_000, Math.min(...due) - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [items, sync]);

  const value = useMemo<CaptureQueue>(
    () => ({
      items,
      sendingId,
      add: async (capture, problem = null) => {
        if (!userId) throw new Error("Sign in to save this product.");
        await addQueued({
          id: capture.id,
          userId,
          projectId: capture.projectId,
          capture,
          createdAt: Date.now(),
          attempts: 1,
          nextAttemptAt: Date.now() + FIRST_RETRY_MS,
          problem,
        });
        await refresh();
      },
      retry: async (id) => {
        const item = items.find((entry) => entry.id === id);
        if (!item || running.current) return;
        // The user chose to retry, so the 7-day limit starts again.
        await putQueued({
          ...item,
          problem: null,
          nextAttemptAt: 0,
          createdAt: Date.now() - item.createdAt > MAX_AGE_MS ? Date.now() : item.createdAt,
        });
        await sync();
      },
      discard: async (id) => {
        await removeQueued(id);
        await refresh();
      },
      clear: async () => {
        // Stop an upload in progress from writing its item back.
        currentUser.current = null;
        if (userId) await clearQueued(userId);
        setItems([]);
      },
    }),
    [items, refresh, sendingId, sync, userId],
  );

  return (
    <CaptureQueueContext.Provider value={value}>{children}</CaptureQueueContext.Provider>
  );
}
