"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { AuthCard } from "@/components/auth-layout";
import { FormFooter } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  api,
  ApiError,
  fetchCsrf,
  queryClient,
  unwrap,
} from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { validateNext } from "@/lib/auth";

const schema = z.object({ code: z.string().min(1, "Enter the code.") });
type FormValues = z.infer<typeof schema>;
type Me = components["schemas"]["Me"];

export function MfaForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = validateNext(searchParams.get("next"));
  const [formError, setFormError] = useState<string | null>(null);
  // The server takes either kind of code in the same field; only the hints differ.
  const [recovery, setRecovery] = useState(false);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  async function onSubmit(values: FormValues) {
    setFormError(null);
    try {
      const data = await unwrap<Me>(
        api.POST("/api/v1/auth/mfa/verify/", { body: values }),
      );
      await fetchCsrf();
      queryClient.setQueryData(["me"], data);
      if (data.must_change_password) {
        router.push(`/change-password?next=${encodeURIComponent(next)}`);
        return;
      }
      router.push(next);
    } catch (err) {
      setFormError(
        err instanceof ApiError && err.status === 429
          ? "Too many attempts. Please sign in again."
          : "Invalid or expired code. Please try again.",
      );
    }
  }

  return (
    <AuthCard
      title="Two-factor verification"
      help={
        recovery
          ? "Enter one of the recovery codes you saved. Each code works once."
          : "Enter the 6-digit code from your authenticator app."
      }
    >
      <form
        className="space-y-4"
        onSubmit={handleSubmit(onSubmit)}
        noValidate
      >
        <Field
          id="code"
          label={recovery ? "Recovery code" : "Code"}
          error={errors.code?.message}
        >
          <Input
            key={recovery ? "recovery" : "app"}
            autoComplete={recovery ? "off" : "one-time-code"}
            inputMode={recovery ? "text" : "numeric"}
            {...register("code")}
          />
        </Field>
        <FormFooter wide error={formError} label="Verify" pending={isSubmitting} />
      </form>
      <Button
        variant="ghost"
        className="mt-3 w-full"
        onClick={() => {
          setRecovery((value) => !value);
          setFormError(null);
          reset({ code: "" });
        }}
      >
        {recovery ? "Use your authenticator app" : "Use a recovery code"}
      </Button>
    </AuthCard>
  );
}
