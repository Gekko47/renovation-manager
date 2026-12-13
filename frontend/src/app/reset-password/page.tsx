"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError, unwrap } from "@/lib/api/client";

const schema = z.object({ email: z.string().email("Enter a valid email address.") });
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
      await unwrap(api.POST("/api/v1/auth/password/reset/request/", { body: values }));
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
    <main className="mx-auto max-w-md p-4 sm:p-6">
      <Card>
        <h1 className="text-xl font-semibold">Reset your password</h1>
        {done ? (
          <p className="mt-3 text-sm">
            If an account exists for that email, a reset link may be sent. Check your inbox and spam folder.
          </p>
        ) : (
          <form className="mt-4 space-y-4" onSubmit={handleSubmit(onSubmit)} noValidate>
            <div className="space-y-1">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" autoComplete="email" {...register("email")} />
              {errors.email ? <p className="text-sm text-red-700">{errors.email.message}</p> : null}
            </div>
            {error ? (
              <p role="alert" className="text-sm text-red-700">
                {error}
              </p>
            ) : null}
            <Button type="submit" className="w-full" disabled={isSubmitting}>
              Request reset link
            </Button>
          </form>
        )}
        <p className="mt-4 text-sm">
          <a className="underline" href="/login">
            Back to sign in
          </a>
        </p>
      </Card>
    </main>
  );
}
