"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { AuthCard, authLinkClassName } from "@/components/auth-layout";
import { FormFooter } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { PasswordInput } from "@/components/ui/password-input";
import { LoadingState } from "@/components/ui/states";
import { api, ApiError, unwrap } from "@/lib/api/client";
import {
  PASSWORD_HINT,
  newPasswordShape,
  passwordsMatch,
} from "@/lib/password";

const schema = z.object(newPasswordShape).refine(...passwordsMatch);
type FormValues = z.infer<typeof schema>;

function ConfirmForm() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  // Kept in state: the effect below removes it from the URL straight away.
  const [token] = useState(() => searchParams.get("token") ?? "");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  // Remove the token from the URL as soon as it has been read.
  useEffect(() => {
    if (token) {
      const params = new URLSearchParams(searchParams.toString());
      params.delete("token");
      const qs = params.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function onSubmit(values: FormValues) {
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/auth/password/reset/confirm/", {
          body: { token, new_password: values.new_password },
        }),
      );
      setDone(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        setError("Too many attempts. Please try again later.");
      } else if (err instanceof ApiError && err.details.new_password) {
        setError(
          err.details.new_password[0] ??
            "Password does not meet the requirements.",
        );
      } else {
        setError(
          "This reset link is invalid or has expired. Please request a new one.",
        );
      }
    }
  }

  if (done) {
    return (
      <AuthCard title="Password changed" help="Sign in with your new password.">
        <Link className={authLinkClassName} href="/login">
          Sign in
        </Link>
      </AuthCard>
    );
  }
  if (!token) {
    return (
      <AuthCard
        title="Choose a new password"
        help="This reset link is incomplete. Open the full link from your email, or request a new one."
      >
        <Link className={authLinkClassName} href="/reset-password">
          Request a new link
        </Link>
      </AuthCard>
    );
  }
  return (
    <AuthCard title="Choose a new password">
      <form className="space-y-4" onSubmit={handleSubmit(onSubmit)} noValidate>
        <Field
          id="new_password"
          label="New password"
          hint={PASSWORD_HINT}
          error={errors.new_password?.message}
        >
          <PasswordInput
            autoComplete="new-password"
            {...register("new_password")}
          />
        </Field>
        <Field
          id="confirm_password"
          label="Confirm new password"
          error={errors.confirm_password?.message}
        >
          <PasswordInput
            autoComplete="new-password"
            {...register("confirm_password")}
          />
        </Field>
        <FormFooter
          wide
          error={error}
          label="Set new password"
          pending={isSubmitting}
        />
      </form>
    </AuthCard>
  );
}

export default function ResetPasswordConfirmPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <ConfirmForm />
    </Suspense>
  );
}
