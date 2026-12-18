"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
      if (err instanceof ApiError && err.status === 429) {
        setFormError("Too many attempts. Please try again later.");
      } else {
        setFormError("Invalid email or password.");
      }
    }
  }

  return (
    <Card className="mx-auto w-full max-w-sm">
      <h2 className="text-2xl font-medium">Sign in</h2>
      <p className="mt-2 text-sm text-neutral-600">
        Use your project account to continue
      </p>
      <form
        className="mt-6 space-y-4"
        onSubmit={handleSubmit(onSubmit)}
        noValidate
      >
        <div className="space-y-1">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            {...register("email")}
          />
          {errors.email ? (
            <p className="text-sm text-red-700">{errors.email.message}</p>
          ) : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            {...register("password")}
          />
          {errors.password ? (
            <p className="text-sm text-red-700">{errors.password.message}</p>
          ) : null}
        </div>
        {formError ? (
          <p role="alert" className="text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          Sign in
        </Button>
      </form>
      <p className="mt-4 text-sm">
        <a className="underline" href="/reset-password">
          Forgot your password?
        </a>
      </p>
    </Card>
  );
}
