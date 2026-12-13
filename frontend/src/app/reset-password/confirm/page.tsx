"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError, unwrap } from "@/lib/api/client";

const schema = z
  .object({
    new_password: z.string().min(12, "Use at least 12 characters."),
    confirm_password: z.string().min(1, "Confirm your new password."),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });
type FormValues = z.infer<typeof schema>;

function ConfirmForm() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") ?? "";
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
        setError(err.details.new_password[0] ?? "Password does not meet the requirements.");
      } else {
        setError("This reset link is invalid or has expired. Please request a new one.");
      }
    }
  }

  return (
    <Card>
      <h1 className="text-xl font-semibold">Choose a new password</h1>
      {done ? (
        <p className="mt-3 text-sm">
          Your password has been changed.{" "}
          <a className="underline" href="/login">
            Sign in
          </a>
        </p>
      ) : (
        <form className="mt-4 space-y-4" onSubmit={handleSubmit(onSubmit)} noValidate>
          <div className="space-y-1">
            <Label htmlFor="new_password">New password</Label>
            <Input id="new_password" type="password" autoComplete="new-password" {...register("new_password")} />
            {errors.new_password ? <p className="text-sm text-red-700">{errors.new_password.message}</p> : null}
          </div>
          <div className="space-y-1">
            <Label htmlFor="confirm_password">Confirm new password</Label>
            <Input id="confirm_password" type="password" autoComplete="new-password" {...register("confirm_password")} />
            {errors.confirm_password ? <p className="text-sm text-red-700">{errors.confirm_password.message}</p> : null}
          </div>
          {error ? (
            <p role="alert" className="text-sm text-red-700">
              {error}
            </p>
          ) : null}
          <Button type="submit" className="w-full" disabled={isSubmitting || !token}>
            Set new password
          </Button>
        </form>
      )}
    </Card>
  );
}

export default function ResetPasswordConfirmPage() {
  return (
    <main className="mx-auto max-w-md p-4 sm:p-6">
      <Suspense fallback={<p className="text-sm">Loading…</p>}>
        <ConfirmForm />
      </Suspense>
    </main>
  );
}
