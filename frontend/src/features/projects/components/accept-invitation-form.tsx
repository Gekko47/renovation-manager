"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { AuthCard, authLinkClassName } from "@/components/auth-layout";
import { FormFooter } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/ui/password-input";
import { defaultProjectLanding } from "@/features/navigation";
import { ApiError } from "@/lib/api/client";
import { PASSWORD_HINT } from "@/lib/password";

import { apiErrorMessage, type InvitationPreview } from "../api";
import { useAcceptInvitation } from "../hooks";
import {
  acceptNewAccountSchema,
  type AcceptNewAccountValues,
} from "../schemas";

/** What the invited person will be able to do, in one sentence. */
const ROLE_HELP: Record<string, string> = {
  owner: "As an owner you can do everything, including managing members.",
  editor: "As an editor you can add and change rooms, items and stores.",
  builder:
    "As a builder you see the approved selections and what is shared with you, and you can comment.",
  viewer:
    "As a viewer you see the approved selections and what is shared with you.",
};

interface AcceptInvitationFormProps {
  token: string;
  preview?: InvitationPreview;
  /** Email of the signed-in user, or null when signed out. Undefined is treated as signed out (new account). */
  signedInEmail?: string | null;
}

export function AcceptInvitationForm({
  token,
  preview,
  signedInEmail = null,
}: AcceptInvitationFormProps) {
  const router = useRouter();
  const acceptInvitation = useAcceptInvitation(token);
  const [formError, setFormError] = useState<string | null>(null);
  const [needsLogin, setNeedsLogin] = useState(false);
  const isSignedIn = Boolean(signedInEmail);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AcceptNewAccountValues>({
    resolver: zodResolver(acceptNewAccountSchema),
  });

  async function accept(body: { display_name: string; password: string }) {
    setFormError(null);
    setNeedsLogin(false);
    try {
      const membership = await acceptInvitation.mutateAsync(body);
      const role = membership.role ?? preview?.role;
      const internal = role === "owner" || role === "editor";
      const projectPath = membership.project
        ? defaultProjectLanding({
            projectId: membership.project,
            viewportWidth:
              typeof window === "undefined" ? 1024 : window.innerWidth,
            membership: {
              role,
              capabilities: internal ? ["internal.view"] : [],
            },
          })
        : "/projects";
      if (isSignedIn) {
        router.push(projectPath);
      } else {
        // Backend creates the account but does not start a session on accept,
        // and the preview only exposes a masked email, so sign-in is required.
        router.push(`/login?next=${encodeURIComponent(projectPath)}`);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setNeedsLogin(true);
      }
      setFormError(apiErrorMessage(err, "Could not accept this invitation."));
    }
  }

  const pending = isSubmitting || acceptInvitation.isPending;

  return (
    <AuthCard
      title="Accept invitation"
      help={
        preview ? (
          <>
            Join{" "}
            <strong className="font-semibold text-ink">
              {preview.project_name}
            </strong>
            . {ROLE_HELP[preview.role]}
          </>
        ) : undefined
      }
    >
      <div className="space-y-4">
        {preview ? (
          <p className="text-secondary text-slate">
            Sent to {preview.masked_email}. Valid until{" "}
            {new Date(preview.expires_at).toLocaleDateString(undefined, {
              dateStyle: "long",
            })}
            .
          </p>
        ) : null}
        {preview?.require_mfa ? (
          <p className="text-secondary text-ink">
            This project needs two-factor authentication. After you sign in, you
            set it up with an authenticator app on your phone.
          </p>
        ) : null}
        {isSignedIn ? (
          <form
            noValidate
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              void accept({ display_name: "", password: "" });
            }}
          >
            <p className="text-body text-ink">
              You are signed in as{" "}
              <strong className="font-semibold">{signedInEmail}</strong>. You
              can accept if this is the invited email address.
            </p>
            <FormFooter
              wide
              error={formError}
              label="Accept invitation"
              pending={pending}
            />
          </form>
        ) : (
          <form
            className="space-y-4"
            noValidate
            onSubmit={handleSubmit(accept)}
          >
            <Field
              id="accept-display-name"
              label="Display name"
              hint="How others in the project see you."
              error={errors.display_name?.message}
            >
              <Input autoComplete="name" {...register("display_name")} />
            </Field>
            <Field
              id="accept-password"
              label="Password"
              hint={`${PASSWORD_HINT} You sign in with it next.`}
              error={errors.password?.message}
            >
              <PasswordInput
                autoComplete="new-password"
                {...register("password")}
              />
            </Field>
            <FormFooter
              wide
              error={formError}
              label="Accept invitation and create account"
              pending={pending}
            />
          </form>
        )}
        {needsLogin ? (
          <Link
            className={authLinkClassName}
            href={`/login?next=${encodeURIComponent(`/invite/${token}`)}`}
          >
            Sign in first, then return to this invitation
          </Link>
        ) : null}
      </div>
    </AuthCard>
  );
}
