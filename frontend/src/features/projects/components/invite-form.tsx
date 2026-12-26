"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { apiErrorMessage, type InvitationCreate } from "../api";
import { useCreateInvitation } from "../hooks";
import { inviteSchema, type InviteValues } from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

export function InviteForm({ projectId }: { projectId: string }) {
  const createInvitation = useCreateInvitation(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const [createdLink, setCreatedLink] = useState<string | null>(null);
  const [mailHref, setMailHref] = useState("");
  const [copied, setCopied] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<InviteValues>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { role: "builder" },
  });

  async function onSubmit(values: InviteValues) {
    setFormError(null);
    setCreatedLink(null);
    setCopied(false);
    // Only writable fields are sent; the generated type also lists read-only fields.
    const body = {
      email: values.email.trim(),
      role: values.role,
      can_approve: values.can_approve ?? false,
      can_view_prices: values.can_view_prices ?? false,
      can_view_budget: values.can_view_budget ?? false,
      can_view_orders: values.can_view_orders ?? false,
      membership_expires_at: values.membership_expires_at
        ? new Date(values.membership_expires_at).toISOString()
        : null,
    } as unknown as InvitationCreate;
    try {
      const created = await createInvitation.mutateAsync(body);
      if (created.invitation_token) {
        const link = `${window.location.origin}/invite/${created.invitation_token}`;
        setCreatedLink(link);
        // Opens the inviter's own mail program; the app sends nothing (ADR 0063).
        const subject = "Your Renovation Manager invitation";
        const text = `You have been invited to a Renovation Manager project.\n\nOpen this link within 7 days to accept:\n${link}`;
        setMailHref(
          `mailto:${encodeURIComponent(body.email)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(text)}`,
        );
      } else {
        setFormError("Invitation created, but no link was returned. Ask the invitee to check their email.");
      }
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not send this invitation."));
    }
  }

  return (
    <Card>
      <h2 className="font-semibold">Invite a member</h2>
      <form className="mt-3 space-y-3" noValidate onSubmit={handleSubmit(onSubmit)}>
        <div className="space-y-1">
          <Label htmlFor="invite-email">Email address</Label>
          <Input id="invite-email" type="email" autoComplete="email" {...register("email")} />
          {errors.email ? <p className="text-sm text-red-700">{errors.email.message}</p> : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor="invite-role">Role</Label>
          <select id="invite-role" className={selectClass} {...register("role")}>
            <option value="editor">Editor</option>
            <option value="builder">Builder</option>
            <option value="viewer">Viewer</option>
            <option value="owner">Owner</option>
          </select>
          {errors.role ? <p className="text-sm text-red-700">{errors.role.message}</p> : null}
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Permissions</legend>
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" className="h-5 w-5" {...register("can_approve")} />
            Can approve decisions (editor role only)
          </label>
          {errors.can_approve ? <p className="text-sm text-red-700">{errors.can_approve.message}</p> : null}
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" className="h-5 w-5" {...register("can_view_prices")} />
            Can view prices (builder/viewer only)
          </label>
          {errors.can_view_prices ? <p className="text-sm text-red-700">{errors.can_view_prices.message}</p> : null}
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" className="h-5 w-5" {...register("can_view_budget")} />
            Can view budget (builder/viewer only)
          </label>
          {errors.can_view_budget ? <p className="text-sm text-red-700">{errors.can_view_budget.message}</p> : null}
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" className="h-5 w-5" {...register("can_view_orders")} />
            Can view orders (builder/viewer only)
          </label>
          {errors.can_view_orders ? <p className="text-sm text-red-700">{errors.can_view_orders.message}</p> : null}
        </fieldset>
        <div className="space-y-1">
          <Label htmlFor="invite-expires">Membership expires (optional)</Label>
          <Input id="invite-expires" type="datetime-local" {...register("membership_expires_at")} />
        </div>
        {formError ? (
          <p role="alert" className="text-sm text-red-700">
            {formError}
          </p>
        ) : null}
        <Button type="submit" disabled={isSubmitting || createInvitation.isPending}>
          Send invitation
        </Button>
      </form>

      {createdLink ? (
        <div className="mt-4 space-y-2 rounded-md border border-amber-300 bg-amber-50 p-3" data-testid="invitation-link">
          <p className="text-sm font-medium text-amber-900">
            Invitation link — shown once. Copy it now; it will not be shown again.
          </p>
          <p className="break-all font-mono text-sm">{createdLink}</p>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={async () => {
                await navigator.clipboard.writeText(createdLink);
                setCopied(true);
              }}
            >
              {copied ? "Copied" : "Copy invitation link"}
            </Button>
            <a
              className="inline-flex min-h-9 items-center rounded-md border border-neutral-300 bg-white px-3 text-xs font-medium underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
              href={mailHref}
            >
              Email this link
            </a>
            <a
              className="inline-flex min-h-9 items-center rounded-md border border-neutral-300 bg-white px-3 text-xs font-medium underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
              href={createdLink}
              target="_blank"
              rel="noopener noreferrer"
            >
              Open invitation link
            </a>
          </div>
          <p className="text-sm text-amber-900">
            Anyone with this link can accept the invitation for the invited email address. Share it only with that
            person.
          </p>
        </div>
      ) : null}
    </Card>
  );
}
