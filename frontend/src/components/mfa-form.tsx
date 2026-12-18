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

const schema = z.object({ code: z.string().min(1, "Enter the code.") });
type FormValues = z.infer<typeof schema>;
type Me = components["schemas"]["Me"];

export function MfaForm() {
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
      if (err instanceof ApiError && err.status === 429) {
        setFormError("Too many attempts. Please sign in again.");
      } else {
        setFormError("Invalid or expired code. Please try again.");
      }
    }
  }

  return (
    <Card className="mx-auto w-full max-w-sm">
      <h1 className="text-xl font-semibold">Two-factor verification</h1>
      <p className="mt-2 text-sm text-neutral-600">
        Enter a code from your authenticator app, or one of your recovery codes.
      </p>
      <form
        className="mt-4 space-y-4"
        onSubmit={handleSubmit(onSubmit)}
        noValidate
      >
        <div className="space-y-1">
          <Label htmlFor="code">Code</Label>
          <Input id="code" autoComplete="one-time-code" {...register("code")} />
          {errors.code ? (
            <p className="text-sm text-red-700">{errors.code.message}</p>
          ) : null}
        </div>
        {formError ? (
          <p role="alert" className="text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          Verify
        </Button>
      </form>
    </Card>
  );
}
