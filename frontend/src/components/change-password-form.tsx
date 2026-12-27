"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { AuthCard } from "@/components/auth-layout";
import { useMe } from "@/components/auth-guard";
import { FormFooter, useSubmit } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { PasswordInput } from "@/components/ui/password-input";
import { api, queryClient, unwrap } from "@/lib/api/client";
import { validateNext } from "@/lib/auth";
import {
  PASSWORD_HINT,
  newPasswordShape,
  passwordsMatch,
} from "@/lib/password";

const schema = z
  .object({
    current_password: z.string().min(1, "Enter your current password."),
    ...newPasswordShape,
  })
  .refine(...passwordsMatch);
type FormValues = z.infer<typeof schema>;

/** Current + new password fields, used on the forced page and in the account. */
export function PasswordFields({
  onChanged,
  wide,
}: {
  onChanged: () => void | Promise<void>;
  wide?: boolean;
}) {
  const { error, submit } = useSubmit("Could not change password.");
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  function onSubmit(values: FormValues) {
    return submit(async () => {
      await unwrap(
        api.POST("/api/v1/auth/password/change/", {
          body: {
            current_password: values.current_password,
            new_password: values.new_password,
          },
        }),
      );
      reset();
      await onChanged();
    });
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit(onSubmit)} noValidate>
      <Field
        id="current_password"
        label="Current password"
        error={errors.current_password?.message}
      >
        <PasswordInput
          autoComplete="current-password"
          {...register("current_password")}
        />
      </Field>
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
        wide={wide}
        error={error}
        label="Change password"
        pending={isSubmitting}
      />
    </form>
  );
}

export function ChangePasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = validateNext(searchParams.get("next"));
  const { data: me } = useMe();

  return (
    <AuthCard
      title="Change your password"
      help={
        me?.must_change_password
          ? "Your account is restricted until you choose a new password."
          : "Choose a new password for your account."
      }
    >
      <PasswordFields
        wide
        onChanged={async () => {
          await queryClient.invalidateQueries({ queryKey: ["me"] });
          router.replace(next);
        }}
      />
    </AuthCard>
  );
}
