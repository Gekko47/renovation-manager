"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useMe } from "@/components/auth-guard";
import { PasswordFields } from "@/components/change-password-form";
import { SourceLink } from "@/components/source-link";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { LoadingState } from "@/components/ui/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { useSignOutGuard } from "@/features/capture/components/sign-out-guard";
import { readPreferences, writePreferences } from "@/features/navigation/storage";
import { ConfirmDialog } from "@/features/projects";
import { api, queryClient, unwrap } from "@/lib/api/client";

import { TwoFactorCard } from "./two-factor";

const cardTitle = "text-section-title font-[620] text-ink";

function Sessions() {
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [pending, setPending] = useState(false);
  const { confirmSignOut, signOutDialog } = useSignOutGuard();

  async function signOut(everywhere: boolean) {
    setConfirming(false);
    if (!(await confirmSignOut())) return;
    setPending(true);
    try {
      if (everywhere) {
        await unwrap(api.POST("/api/v1/auth/sessions/revoke-all/"));
      } else {
        await unwrap(api.POST("/api/v1/auth/logout/"));
      }
    } catch {
      // Session may already be gone; always return to login.
    }
    queryClient.clear();
    router.push("/login");
  }

  return (
    <Card>
      <h2 className={cardTitle}>Signed-in devices</h2>
      <p className="mt-1 text-body text-slate">
        Lost a phone, or used a shared computer? Sign out everywhere, then
        change your password.
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button
          variant="secondary"
          disabled={pending}
          onClick={() => void signOut(false)}
        >
          Sign out
        </Button>
        <Button
          variant="secondary"
          disabled={pending}
          onClick={() => setConfirming(true)}
        >
          Sign out everywhere
        </Button>
      </div>
      <ConfirmDialog
        open={confirming}
        title="Sign out everywhere?"
        description="Every device, including this one, has to sign in again."
        confirmLabel="Sign out all devices"
        pending={pending}
        onCancel={() => setConfirming(false)}
        onConfirm={() => void signOut(true)}
      />
      {signOutDialog}
    </Card>
  );
}

function Preferences({ userId }: { userId: string }) {
  const [openOnlyProject, setOpenOnlyProject] = useState(
    () => readPreferences(userId).openOnlyProject ?? true,
  );
  return (
    <Card>
      <h2 className={cardTitle}>On this device</h2>
      <label className="mt-2 flex min-h-11 cursor-pointer items-center gap-3 text-body text-ink">
        <input
          type="checkbox"
          className="h-5 w-5 accent-blueprint"
          checked={openOnlyProject}
          onChange={(event) => {
            setOpenOnlyProject(event.target.checked);
            writePreferences(userId, { openOnlyProject: event.target.checked });
          }}
        />
        Open my project straight away when I have only one
      </label>
    </Card>
  );
}

export function AccountSettings() {
  const { data: me } = useMe();
  const { showToast } = useToast();
  if (!me) return <LoadingState label="Loading your account…" />;

  return (
    <div className="mx-auto w-full max-w-narrow space-y-5">
      <PageHeader title="Account" subtitle={`${me.display_name}, ${me.email}`} />
      <Tabs defaultValue="security">
        <TabsList aria-label="Account sections">
          <TabsTrigger value="security">Security</TabsTrigger>
          <TabsTrigger value="sessions">Sessions</TabsTrigger>
          <TabsTrigger value="preferences">Preferences</TabsTrigger>
        </TabsList>
        <TabsContent value="security" className="space-y-5">
          <Card>
            <h2 className={cardTitle}>Password</h2>
            <div className="mt-4">
              <PasswordFields
                onChanged={() =>
                  showToast({
                    message:
                      "Password changed. Other devices have been signed out.",
                  })
                }
              />
            </div>
          </Card>
          <TwoFactorCard enabled={me.mfa_enabled} />
        </TabsContent>
        <TabsContent value="sessions">
          <Sessions />
        </TabsContent>
        <TabsContent value="preferences">
          <Preferences userId={me.id} />
        </TabsContent>
      </Tabs>
      <SourceLink />
    </div>
  );
}
