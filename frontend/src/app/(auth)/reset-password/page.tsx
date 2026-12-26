"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { AuthCard, authLinkClassName } from "@/components/auth-layout";
import { FormFooter } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { api, ApiError, unwrap } from "@/lib/api/client";

const schema = z.object({
  email: z.string().email("Enter a valid email address."),
});
type FormValues = z.infer<typeof schema>;

export default function ResetPasswordPage() {
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  async function onSubmit(values: FormValues) {
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/auth/password/reset/request/", { body: values }),
      );
      setDone(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        setError("Too many attempts. Please try again later.");
      } else {
        // Generic wording either way; never promise delivery.
        setDone(true);
      }
    }
  }

  return (
    <AuthCard
      title="Reset your password"
      help={
        done
          ? undefined
          : "Enter your email address and we will try to send you a link."
      }
    >
      {done ? (
        <p role="status" className="text-body text-ink">
          If an account exists for that email, a reset link may be sent. Check
          your inbox and spam folder. If nothing arrives, ask the person who
          runs this app to set a new password for you.
        </p>
      ) : (
        <form
          className="space-y-4"
          onSubmit={handleSubmit(onSubmit)}
          noValidate
        >
          <Field id="email" label="Email" error={errors.email?.message}>
            <Input type="email" autoComplete="email" {...register("email")} />
          </Field>
          <FormFooter
            wide
            error={error}
            label="Request reset link"
            pending={isSubmitting}
          />
        </form>
      )}
      <Link className={`${authLinkClassName} mt-3`} href="/login">
        Back to sign in
      </Link>
    </AuthCard>
  );
}
