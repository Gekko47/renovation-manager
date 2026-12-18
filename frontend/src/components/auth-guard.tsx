"use client";

import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { api, ApiError, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Me = components["schemas"]["Me"];

export function useMe() {
  return useQuery<Me>({
    queryKey: ["me"],
    queryFn: async () => unwrap<Me>(api.GET("/api/v1/auth/me/")),
  });
}

const PASSWORD_CHANGE_PATH = "/change-password";

function normalizedPath(pathname: string | null): string {
  const trimmed = (pathname || "/").replace(/\/+$/, "");
  return trimmed || "/";
}

export function AuthGuard({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { data, isLoading, error } = useMe();
  const mustChangePassword = data?.must_change_password === true;
  // next.config trailingSlash=true makes usePathname return "/change-password/";
  // normalize so the forced-change route itself is not redirected in a loop.
  const currentPath = normalizedPath(pathname);

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) {
      const next = encodeURIComponent(pathname || "/account");
      router.replace(`/login?next=${next}`);
      return;
    }
    // ADR 0044: a bootstrap admin is restricted on every API route until the
    // forced first password change; redirect and never render the app shell.
    if (mustChangePassword && currentPath !== PASSWORD_CHANGE_PATH) {
      const next = encodeURIComponent(currentPath || "/projects");
      router.replace(`/change-password?next=${next}`);
    }
  }, [currentPath, error, pathname, router, mustChangePassword]);

  if (isLoading) return <p className="p-6 text-sm">Loading…</p>;
  if (!data) return <p className="p-6 text-sm">Redirecting to sign in…</p>;
  if (mustChangePassword && currentPath !== PASSWORD_CHANGE_PATH) {
    return <p className="p-6 text-sm">Password change required…</p>;
  }
  return <>{children}</>;
}
