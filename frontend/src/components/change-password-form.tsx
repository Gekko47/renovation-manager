"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useMe } from "@/components/auth-guard";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError, queryClient, unwrap } from "@/lib/api/client";
import { validateNext } from "@/lib/auth";

const schema = z
  .object({
    current_password: z.string().min(1, "Enter your current password."),
    new_password: z.string().min(12, "Use at least 12 characters."),
    confirm_password: z.string().min(1, "Confirm your new password."),
  })
  .refine((values) => values.new_password === values.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });
type FormValues = z.infer<typeof schema>;

function errorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    if (err.status === 429) return "Too many attempts. Please try again later.";
    const first = Object.values(err.details)[0]?.[0];
    return first ?? fallback;
  }
  return fallback;
}

export function ChangePasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = validateNext(searchParams.get("next"));
  const { data: me } = useMe();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  async function onSubmit(values: FormValues) {
    setFormError(null);
    try {
      await unwrap(
        api.POST("/api/v1/auth/password/change/", {
          body: {
            current_password: values.current_password,
            new_password: values.new_password,
          },
        }),
      );
      reset();
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      router.replace(next);
    } catch (err) {
      setFormError(errorMessage(err, "Could not change password."));
    }
  }

  return (
    <Card className="mx-auto w-full max-w-md">
      <h1 className="text-2xl font-medium">Change your password</h1>
      <p className="mt-2 text-sm text-neutral-600">
        {me?.must_change_password
          ? "Your account is restricted until you choose a new password."
          : "Choose a new password for your account."}
      </p>
      <form
        className="mt-6 space-y-4"
        onSubmit={handleSubmit(onSubmit)}
        noValidate
      >
        <div className="space-y-1">
          <Label htmlFor="current_password">Current password</Label>
          <Input
            id="current_password"
            type="password"
            autoComplete="current-password"
            {...register("current_password")}
          />
          {errors.current_password ? (
            <p className="text-sm text-red-700">
              {errors.current_password.message}
            </p>
          ) : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor="new_password">New password</Label>
          <Input
            id="new_password"
            type="password"
            autoComplete="new-password"
            {...register("new_password")}
          />
          {errors.new_password ? (
            <p className="text-sm text-red-700">
              {errors.new_password.message}
            </p>
          ) : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor="confirm_password">Confirm new password</Label>
          <Input
            id="confirm_password"
            type="password"
            autoComplete="new-password"
            {...register("confirm_password")}
          />
          {errors.confirm_password ? (
            <p className="text-sm text-red-700">
              {errors.confirm_password.message}
            </p>
          ) : null}
        </div>
        {formError ? (
          <p role="alert" className="text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          Change password
        </Button>
      </form>
    </Card>
  );
}
