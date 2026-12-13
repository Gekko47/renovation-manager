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

export function AuthGuard({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { data, isLoading, error } = useMe();

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) {
      const next = encodeURIComponent(pathname || "/account");
      router.replace(`/login?next=${next}`);
    }
  }, [error, pathname, router]);

  if (isLoading) return <p className="p-6 text-sm">Loading…</p>;
  if (!data) return <p className="p-6 text-sm">Redirecting to sign in…</p>;
  return <>{children}</>;
}
