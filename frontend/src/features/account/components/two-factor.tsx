"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/ui/password-input";
import { Sheet } from "@/components/ui/sheet";
import { useToast } from "@/components/ui/toast";
import { api, queryClient, unwrap } from "@/lib/api/client";

const codeSchema = z.object({ code: z.string().min(1, "Enter the code.") });
const passwordCodeSchema = z.object({
  password: z.string().min(1, "Enter your password."),
  code: z.string().min(1, "Enter the code."),
});
type PasswordCodeValues = z.infer<typeof passwordCodeSchema>;

const refreshMe = () => queryClient.invalidateQueries({ queryKey: ["me"] });

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="secondary"
      size="compact"
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setCopied(true);
      }}
    >
      {copied ? "Copied" : label}
    </Button>
  );
}

function RecoveryCodes({
  codes,
  onDone,
}: {
  codes: string[];
  onDone: () => void;
}) {
  return (
    <div
      data-testid="recovery-codes"
      className="mt-4 space-y-3 rounded-card border border-rust bg-rust-tint p-4"
    >
      <p className="font-semibold text-ink">
        Save these recovery codes now. They are shown only once.
      </p>
      <p className="text-secondary text-ink">
        Each one signs you in once if you lose your phone.
      </p>
      <ul className="grid grid-cols-2 gap-1 font-mono text-secondary text-ink">
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <CopyButton text={codes.join("\n")} label="Copy all" />
        <Button size="compact" onClick={onDone}>
          Done
        </Button>
      </div>
    </div>
  );
}

function SetupForm({ onCodes }: { onCodes: (codes: string[]) => void }) {
  const [setup, setSetup] = useState<{
    secret: string;
    provisioning_uri: string;
  } | null>(null);
  const start = useSubmit("Could not start the setup.");
  const confirm = useSubmit("Invalid code.");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof codeSchema>>({
    resolver: zodResolver(codeSchema),
  });

  if (!setup) {
    return (
      <div className="mt-4 space-y-2">
        <Button
          variant="secondary"
          onClick={() =>
            void start.submit(async () => {
              setSetup(await unwrap(api.POST("/api/v1/auth/mfa/totp/setup/")));
            })
          }
        >
          Set up authenticator app
        </Button>
        {start.error ? (
          <p role="alert" className="text-secondary font-medium text-danger">
            {start.error}
          </p>
        ) : null}
      </div>
    );
  }
  return (
    <div className="mt-4 space-y-4">
      <p className="text-body text-ink">
        Scan this with your authenticator app, or enter the key by hand. Then
        type the 6-digit code it shows.
      </p>
      <div className="flex justify-center">
        <QRCodeSVG
          value={setup.provisioning_uri}
          size={180}
          title="Setup code for your authenticator app"
        />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <code
          data-testid="mfa-secret"
          className="break-all font-mono text-secondary text-ink"
        >
          {setup.secret}
        </code>
        <CopyButton text={setup.secret} label="Copy key" />
      </div>
      <form
        className="space-y-4"
        noValidate
        onSubmit={handleSubmit((values) =>
          confirm.submit(async () => {
            const data = await unwrap<{ recovery_codes: string[] }>(
              api.POST("/api/v1/auth/mfa/totp/confirm/", { body: values }),
            );
            onCodes(data.recovery_codes);
            await refreshMe();
          }),
        )}
      >
        <Field
          id="confirm_code"
          label="Code from your app"
          error={errors.code?.message}
        >
          <Input
            inputMode="numeric"
            autoComplete="one-time-code"
            {...register("code")}
          />
        </Field>
        <FormFooter
          error={confirm.error}
          label="Confirm and enable"
          pending={isSubmitting}
        />
      </form>
    </div>
  );
}

/** Changing two-factor always needs the password and a current code. */
function PasswordCodeSheet({
  open,
  onOpenChange,
  title,
  description,
  label,
  fallback,
  save,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  label: string;
  fallback: string;
  save: (values: PasswordCodeValues) => Promise<void>;
}) {
  const { error, submit } = useSubmit(fallback);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<PasswordCodeValues>({
    resolver: zodResolver(passwordCodeSchema),
  });
  return (
    <Sheet
      open={open}
      onOpenChange={(next) => {
        if (!next) reset();
        onOpenChange(next);
      }}
      title={title}
      description={description}
    >
      <form
        className="space-y-4"
        noValidate
        onSubmit={handleSubmit((values) =>
          submit(async () => {
            await save(values);
            reset();
            onOpenChange(false);
          }),
        )}
      >
        <Field
          id="mfa_password"
          label="Password"
          error={errors.password?.message}
        >
          <PasswordInput
            autoComplete="current-password"
            {...register("password")}
          />
        </Field>
        <Field
          id="mfa_code"
          label="Authenticator code"
          error={errors.code?.message}
        >
          <Input
            inputMode="numeric"
            autoComplete="one-time-code"
            {...register("code")}
          />
        </Field>
        <FormFooter error={error} label={label} pending={isSubmitting} />
      </form>
    </Sheet>
  );
}

export function TwoFactorCard({
  enabled,
  onSetupDone,
}: {
  enabled: boolean;
  /** Called when the person has seen their recovery codes. */
  onSetupDone?: () => void;
}) {
  const { showToast } = useToast();
  const [codes, setCodes] = useState<string[] | null>(null);
  const [dialog, setDialog] = useState<"codes" | "disable" | null>(null);
  const onOpenChange = (open: boolean) => {
    if (!open) setDialog(null);
  };

  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-section-title font-[620] text-ink">
          Two-factor authentication
        </h2>
        <Badge variant={enabled ? "sage" : "neutral"}>
          {enabled ? "On" : "Off"}
        </Badge>
      </div>
      <p className="mt-1 text-body text-slate">
        Signing in also asks for a code from an app on your phone.
      </p>
      {codes ? (
        <RecoveryCodes
          codes={codes}
          onDone={() => {
            setCodes(null);
            onSetupDone?.();
          }}
        />
      ) : enabled ? (
        <div className="mt-4 flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setDialog("codes")}>
            New recovery codes
          </Button>
          <Button variant="secondary" onClick={() => setDialog("disable")}>
            Turn off
          </Button>
        </div>
      ) : (
        <SetupForm onCodes={setCodes} />
      )}
      <PasswordCodeSheet
        open={dialog === "codes"}
        onOpenChange={onOpenChange}
        title="New recovery codes"
        description="Your old recovery codes stop working."
        label="Create new codes"
        fallback="Could not create new recovery codes."
        save={async (values) => {
          const data = await unwrap<{ recovery_codes: string[] }>(
            api.POST("/api/v1/auth/mfa/totp/recovery-codes/regenerate/", {
              body: values,
            }),
          );
          setCodes(data.recovery_codes);
        }}
      />
      <PasswordCodeSheet
        open={dialog === "disable"}
        onOpenChange={onOpenChange}
        title="Turn off two-factor authentication?"
        description="Your password alone will be enough to sign in."
        label="Turn off"
        fallback="Could not turn off two-factor authentication."
        save={async (values) => {
          await unwrap(
            api.POST("/api/v1/auth/mfa/totp/disable/", { body: values }),
          );
          await refreshMe();
          showToast({ message: "Two-factor authentication is off." });
        }}
      />
    </Card>
  );
}
