"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { AuthGuard, useMe } from "@/components/auth-guard";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError, queryClient, unwrap } from "@/lib/api/client";

const passwordChangeSchema = z
  .object({
    current_password: z.string().min(1, "Enter your current password."),
    new_password: z.string().min(12, "Use at least 12 characters."),
    confirm_password: z.string().min(1, "Confirm your new password."),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });
type PasswordChangeValues = z.infer<typeof passwordChangeSchema>;

const codeSchema = z.object({ code: z.string().min(1, "Enter the code.") });
const passwordCodeSchema = z.object({
  password: z.string().min(1, "Enter your password."),
  code: z.string().min(1, "Enter the code."),
});

function errorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    if (err.status === 429) return "Too many attempts. Please try again later.";
    const first = Object.values(err.details)[0]?.[0];
    return first ?? fallback;
  }
  return fallback;
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="outline"
      size="sm"
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setCopied(true);
      }}
    >
      {copied ? "Copied" : label}
    </Button>
  );
}

function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  return (
    <div data-testid="recovery-codes" className="mt-3 space-y-2 rounded-md border border-amber-300 bg-amber-50 p-3">
      <p className="text-sm font-medium">Save these recovery codes now — they are shown only once.</p>
      <ul className="grid grid-cols-2 gap-1 font-mono text-sm">
        {codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
      <div className="flex gap-2">
        <CopyButton text={codes.join("\n")} label="Copy all" />
        <Button variant="outline" size="sm" onClick={onDone}>
          Done
        </Button>
      </div>
    </div>
  );
}

function AccountContent() {
  const router = useRouter();
  const { data: me } = useMe();
  const [message, setMessage] = useState<string | null>(null);
  const [setup, setSetup] = useState<{ secret: string; provisioning_uri: string } | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);

  const pwForm = useForm<PasswordChangeValues>({ resolver: zodResolver(passwordChangeSchema) });
  const confirmForm = useForm<z.infer<typeof codeSchema>>({ resolver: zodResolver(codeSchema) });
  const disableForm = useForm<z.infer<typeof passwordCodeSchema>>({ resolver: zodResolver(passwordCodeSchema) });
  const regenForm = useForm<z.infer<typeof passwordCodeSchema>>({ resolver: zodResolver(passwordCodeSchema) });

  async function signOut(revokeAll: boolean) {
    try {
      if (revokeAll) {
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

  if (!me) return null;

  return (
    <div className="space-y-4">
      <Card>
        <h1 className="text-xl font-semibold">Account</h1>
        <dl className="mt-2 space-y-1 text-sm">
          <div>
            <dt className="font-medium">Name</dt>
            <dd>{me.display_name}</dd>
          </div>
          <div>
            <dt className="font-medium">Email</dt>
            <dd>{me.email}</dd>
          </div>
          <div>
            <dt className="font-medium">Two-factor authentication</dt>
            <dd>{me.mfa_enabled ? "Enabled" : "Not enabled"}</dd>
          </div>
        </dl>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => signOut(false)}>
            Sign out
          </Button>
          <Button variant="outline" onClick={() => signOut(true)}>
            Sign out everywhere
          </Button>
        </div>
      </Card>

      {message ? (
        <p role="status" className="text-sm text-neutral-800">
          {message}
        </p>
      ) : null}

      <Card>
        <h2 className="font-semibold">Change password</h2>
        <form
          className="mt-3 space-y-3"
          noValidate
          onSubmit={pwForm.handleSubmit(async (values) => {
            setMessage(null);
            try {
              await unwrap(
                api.POST("/api/v1/auth/password/change/", {
                  body: { current_password: values.current_password, new_password: values.new_password },
                }),
              );
              pwForm.reset();
              setMessage("Password changed. Other sessions have been signed out.");
            } catch (err) {
              setMessage(errorMessage(err, "Could not change password."));
            }
          })}
        >
          <div className="space-y-1">
            <Label htmlFor="current_password">Current password</Label>
            <Input id="current_password" type="password" autoComplete="current-password" {...pwForm.register("current_password")} />
            {pwForm.formState.errors.current_password ? <p className="text-sm text-red-700">{pwForm.formState.errors.current_password.message}</p> : null}
          </div>
          <div className="space-y-1">
            <Label htmlFor="new_password">New password</Label>
            <Input id="new_password" type="password" autoComplete="new-password" {...pwForm.register("new_password")} />
            {pwForm.formState.errors.new_password ? <p className="text-sm text-red-700">{pwForm.formState.errors.new_password.message}</p> : null}
          </div>
          <div className="space-y-1">
            <Label htmlFor="confirm_password">Confirm new password</Label>
            <Input id="confirm_password" type="password" autoComplete="new-password" {...pwForm.register("confirm_password")} />
            {pwForm.formState.errors.confirm_password ? <p className="text-sm text-red-700">{pwForm.formState.errors.confirm_password.message}</p> : null}
          </div>
          <Button type="submit" disabled={pwForm.formState.isSubmitting}>
            Change password
          </Button>
        </form>
      </Card>

      <Card>
        <h2 className="font-semibold">Two-factor authentication</h2>
        {!me.mfa_enabled ? (
          <div className="mt-3 space-y-3">
            <p className="text-sm text-neutral-600">Set up an authenticator app for an extra layer of security.</p>
            <Button
              variant="outline"
              onClick={async () => {
                setMessage(null);
                try {
                  const data = await unwrap<{ secret: string; provisioning_uri: string }>(api.POST("/api/v1/auth/mfa/totp/setup/"));
                  setSetup(data);
                } catch (err) {
                  setMessage(errorMessage(err, "Could not start MFA setup."));
                }
              }}
            >
              Set up authenticator app
            </Button>
            {setup ? (
              <div className="space-y-3">
                <div className="flex justify-center">
                  <QRCodeSVG value={setup.provisioning_uri} size={180} />
                </div>
                <div className="flex items-center gap-2">
                  <code data-testid="mfa-secret" className="break-all font-mono text-sm">{setup.secret}</code>
                  <CopyButton text={setup.secret} label="Copy secret" />
                </div>
                <form
                  className="space-y-2"
                  noValidate
                  onSubmit={confirmForm.handleSubmit(async (values) => {
                    setMessage(null);
                    try {
                      const data = await unwrap<{ recovery_codes: string[] }>(api.POST("/api/v1/auth/mfa/totp/confirm/", { body: values }));
                      setRecoveryCodes(data.recovery_codes);
                      setSetup(null);
                      await queryClient.invalidateQueries({ queryKey: ["me"] });
                    } catch (err) {
                      setMessage(errorMessage(err, "Invalid code."));
                    }
                  })}
                >
                  <div className="space-y-1">
                    <Label htmlFor="confirm_code">Code from your app</Label>
                    <Input id="confirm_code" autoComplete="one-time-code" {...confirmForm.register("code")} />
                  </div>
                  <Button type="submit">Confirm and enable</Button>
                </form>
              </div>
            ) : null}
          </div>
        ) : (
          <div className="mt-3 space-y-6">
            <form
              className="space-y-2"
              noValidate
              onSubmit={regenForm.handleSubmit(async (values) => {
                setMessage(null);
                try {
                  const data = await unwrap<{ recovery_codes: string[] }>(api.POST("/api/v1/auth/mfa/totp/recovery-codes/regenerate/", { body: values }));
                  setRecoveryCodes(data.recovery_codes);
                  regenForm.reset();
                } catch (err) {
                  setMessage(errorMessage(err, "Could not regenerate recovery codes."));
                }
              })}
            >
              <h3 className="text-sm font-medium">Regenerate recovery codes</h3>
              <div className="space-y-1">
                <Label htmlFor="regen_password">Password</Label>
                <Input id="regen_password" type="password" autoComplete="current-password" {...regenForm.register("password")} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="regen_code">Authenticator code</Label>
                <Input id="regen_code" autoComplete="one-time-code" {...regenForm.register("code")} />
              </div>
              <Button type="submit" variant="outline">
                Regenerate recovery codes
              </Button>
            </form>
            <form
              className="space-y-2"
              noValidate
              onSubmit={disableForm.handleSubmit(async (values) => {
                setMessage(null);
                try {
                  await unwrap(api.POST("/api/v1/auth/mfa/totp/disable/", { body: values }));
                  setRecoveryCodes(null);
                  await queryClient.invalidateQueries({ queryKey: ["me"] });
                  setMessage("Two-factor authentication disabled.");
                } catch (err) {
                  setMessage(errorMessage(err, "Could not disable two-factor authentication."));
                }
              })}
            >
              <h3 className="text-sm font-medium">Disable two-factor authentication</h3>
              <div className="space-y-1">
                <Label htmlFor="disable_password">Password</Label>
                <Input id="disable_password" type="password" autoComplete="current-password" {...disableForm.register("password")} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="disable_code">Authenticator code</Label>
                <Input id="disable_code" autoComplete="one-time-code" {...disableForm.register("code")} />
              </div>
              <Button type="submit" variant="destructive">
                Disable two-factor authentication
              </Button>
            </form>
          </div>
        )}
        {recoveryCodes ? <RecoveryCodes codes={recoveryCodes} onDone={() => setRecoveryCodes(null)} /> : null}
      </Card>
    </div>
  );
}

export default function AccountPage() {
  return (
    <main className="mx-auto w-full max-w-2xl p-4 sm:p-6">
      <AuthGuard>
        <AccountContent />
      </AuthGuard>
    </main>
  );
}
