"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { AuthCard, authLinkClassName } from "@/components/auth-layout";
import { FormFooter } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/ui/password-input";
import {
  api,
  ApiError,
  fetchCsrf,
  queryClient,
  unwrap,
} from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { validateNext } from "@/lib/auth";

const schema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});
type FormValues = z.infer<typeof schema>;
type Me = components["schemas"]["Me"];

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = validateNext(searchParams.get("next"));
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  async function onSubmit(values: FormValues) {
    setFormError(null);
    try {
      const data = await unwrap<Me & { mfa_required?: boolean }>(
        api.POST("/api/v1/auth/login/", { body: values }),
      );
      if ("mfa_required" in data && data.mfa_required) {
        router.push(`/mfa?next=${encodeURIComponent(next)}`);
        return;
      }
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
          ? "Too many wrong passwords. Wait up to 15 minutes, or reset your password."
          : "Invalid email or password.",
      );
    }
  }

  return (
    <AuthCard title="Sign in" help="Use the account you were invited with.">
      <form className="space-y-4" onSubmit={handleSubmit(onSubmit)} noValidate>
        <Field id="email" label="Email" error={errors.email?.message}>
          <Input type="email" autoComplete="email" {...register("email")} />
        </Field>
        <Field id="password" label="Password" error={errors.password?.message}>
          <PasswordInput
            autoComplete="current-password"
            {...register("password")}
          />
        </Field>
        <FormFooter
          wide
          error={formError}
          label="Sign in"
          pending={isSubmitting}
        />
      </form>
      <Link className={`${authLinkClassName} mt-3`} href="/reset-password">
        Forgot your password?
      </Link>
    </AuthCard>
  );
}
