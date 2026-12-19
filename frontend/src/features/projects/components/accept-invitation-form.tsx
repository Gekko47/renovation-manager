"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { defaultProjectLanding } from "@/features/navigation";
import { ApiError } from "@/lib/api/client";

import { apiErrorMessage, type InvitationPreview } from "../api";
import { useAcceptInvitation } from "../hooks";
import { acceptNewAccountSchema, type AcceptNewAccountValues } from "../schemas";

interface AcceptInvitationFormProps {
  token: string;
  preview?: InvitationPreview;
  /** Email of the signed-in user, or null when signed out. Undefined is treated as signed out (new account). */
  signedInEmail?: string | null;
}

export function AcceptInvitationForm({ token, preview, signedInEmail = null }: AcceptInvitationFormProps) {
  const router = useRouter();
  const acceptInvitation = useAcceptInvitation(token);
  const [formError, setFormError] = useState<string | null>(null);
  const [needsLogin, setNeedsLogin] = useState(false);
  const isSignedIn = Boolean(signedInEmail);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AcceptNewAccountValues>({ resolver: zodResolver(acceptNewAccountSchema) });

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

  return (
    <Card className="mx-auto w-full max-w-md">
      <h1 className="text-xl font-semibold">Accept invitation</h1>
      {preview ? (
        <div className="mt-2 space-y-1 text-sm text-neutral-700">
          <p>
            You have been invited to join <span className="font-medium text-neutral-900">{preview.project_name}</span>{" "}
            as <span className="font-medium text-neutral-900">{preview.role}</span>.
          </p>
          <p>
            Invited email: <span className="font-medium text-neutral-900">{preview.masked_email}</span>
          </p>
          <p>Expires: {new Date(preview.expires_at).toLocaleString()}</p>
        </div>
      ) : null}

      {isSignedIn ? (
        <div className="mt-4 space-y-3">
          <p className="text-sm text-neutral-700">
            You are signed in as <span className="font-medium">{signedInEmail}</span>. If this is the invited email
            address, you can accept this invitation now.
          </p>
          <form
            noValidate
            onSubmit={(event) => {
              event.preventDefault();
              void accept({ display_name: "", password: "" });
            }}
          >
            <Button type="submit" className="w-full" disabled={isSubmitting || acceptInvitation.isPending}>
              Accept invitation
            </Button>
          </form>
        </div>
      ) : (
        <form
          className="mt-4 space-y-4"
          noValidate
          onSubmit={handleSubmit(async (values) => {
            await accept(values);
          })}
        >
          <p className="text-sm text-neutral-700">
            Create your account to accept this invitation. Use the invited email address when you sign in afterwards.
          </p>
          <div className="space-y-1">
            <Label htmlFor="accept-display-name">Display name</Label>
            <Input id="accept-display-name" autoComplete="name" {...register("display_name")} />
            {errors.display_name ? <p className="text-sm text-red-700">{errors.display_name.message}</p> : null}
          </div>
          <div className="space-y-1">
            <Label htmlFor="accept-password">Password</Label>
            <Input id="accept-password" type="password" autoComplete="new-password" {...register("password")} />
            {errors.password ? <p className="text-sm text-red-700">{errors.password.message}</p> : null}
          </div>
          <Button type="submit" className="w-full" disabled={isSubmitting || acceptInvitation.isPending}>
            Accept invitation and create account
          </Button>
        </form>
      )}

      {formError ? (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {formError}
        </p>
      ) : null}
      {needsLogin ? (
        <p className="mt-2 text-sm">
          <a
            className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
            href={`/login?next=${encodeURIComponent(`/invite/${token}`)}`}
          >
            Sign in first, then return to this invitation
          </a>
        </p>
      ) : null}
    </Card>
  );
}
