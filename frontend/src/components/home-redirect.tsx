"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useMe, type Me } from "@/components/auth-guard";
import { ErrorState } from "@/components/ui/states";
import { ApiError } from "@/lib/api/client";

/**
 * Pure `/` redirect target (Q-04): signed in → `/projects`, signed out →
 * `/login`; a forced password change keeps its `/change-password?next=…` path.
 */
export function homeRedirectTarget({
  data,
  isLoading,
  error,
}: {
  data?: Me | null;
  isLoading: boolean;
  error?: unknown;
}): string | null {
  if (isLoading) return null;
  if (data) {
    if (data.must_change_password) {
      return `/change-password?next=${encodeURIComponent("/projects")}`;
    }
    return "/projects";
  }
  if (error instanceof ApiError && error.status === 401) return "/login";
  return null;
}

/** Client-side auth-aware landing at `/` (static export friendly). */
export function HomeRedirect() {
  const router = useRouter();
  const { data, isLoading, error } = useMe();
  const target = homeRedirectTarget({ data, isLoading, error });

  useEffect(() => {
    if (target) router.replace(target);
  }, [router, target]);

  const hardError =
    Boolean(error) &&
    !(error instanceof ApiError && error.status === 401);

  return (
    <main
      id="main-content"
      tabIndex={-1}
      className="mx-auto flex min-h-screen max-w-md flex-col justify-center p-4 focus:outline-none"
    >
      {hardError ? (
        <ErrorState message="Could not check your session. Reload the page to try again." />
      ) : (
        <p role="status" className="text-secondary text-slate">
          Redirecting…
        </p>
      )}
    </main>
  );
}
