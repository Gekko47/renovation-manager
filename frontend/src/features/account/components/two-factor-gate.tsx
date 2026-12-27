"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";

import { useMe } from "@/components/auth-guard";
import { Button } from "@/components/ui/button";
import { api, queryClient, unwrap } from "@/lib/api/client";

import { TwoFactorCard } from "./two-factor";

/**
 * With REQUIRE_ADMIN_MFA the server refuses everything until an administrator has
 * set up two-factor authentication (ADR 0067), so this takes the place of the app.
 */
export function TwoFactorGate({ children }: { children: ReactNode }) {
  const router = useRouter();
  const { data: me } = useMe();
  const needed = me?.mfa_setup_required === true;
  // Setup is complete before the recovery codes were read, so stay until "Done".
  const [open, setOpen] = useState(needed);
  if (needed && !open) setOpen(true);
  if (!needed && !open) return <>{children}</>;

  async function signOut() {
    try {
      await unwrap(api.POST("/api/v1/auth/logout/"));
    } catch {
      // Session may already be gone; always return to login.
    }
    queryClient.clear();
    router.push("/login");
  }

  return (
    <main className="min-h-screen bg-plaster px-page py-10">
      <div className="mx-auto w-full max-w-narrow space-y-5">
        <h1 className="text-page-title font-[680] text-ink">
          Set up two-factor authentication
        </h1>
        <p className="text-body text-slate">
          This server asks everyone who can create projects to use it. It takes about a
          minute.
        </p>
        <TwoFactorCard
          enabled={me?.mfa_enabled ?? false}
          onSetupDone={() => setOpen(false)}
        />
        <Button variant="ghost" onClick={() => void signOut()}>
          Sign out
        </Button>
      </div>
    </main>
  );
}
