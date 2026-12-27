"use client";

import { Check, Copy, MoreHorizontal } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { PageHeader } from "@/components/ui/page-header";
import { Sheet } from "@/components/ui/sheet";
import { formatDay } from "@/lib/dates";

import {
  apiErrorMessage,
  getMyMembership,
  hasCapability,
  isExternalRole,
  type Invitation,
  type InvitationCreate,
  type Membership,
  type ProjectDetail,
} from "../api";
import {
  useCreateInvitation,
  useInvitations,
  useMembers,
  useRevokeInvitation,
  useRevokeMember,
  useUpdateMember,
} from "../hooks";
import { ROLE_LABELS, extraAccess } from "../labels";
import { ConfirmDialog } from "./confirm-dialog";
import { MemberAccessForm } from "./member-access-form";
import { EmptyState, ErrorState, ForbiddenState, LoadingState } from "./states";

function ActionError({ message }: { message: string | null }) {
  return message ? (
    <p role="alert" className="text-secondary font-medium text-danger">
      {message}
    </p>
  ) : null;
}

/** The link is shown once; the server keeps only its hash. */
function InvitationLink({ email, link }: { email: string; link: string }) {
  const [copied, setCopied] = useState(false);
  // Opens the inviter's own mail program; the app sends nothing (ADR 0063).
  const subject = "Your Renovation Manager invitation";
  const text = `You have been invited to a Renovation Manager project.\n\nOpen this link within 7 days to accept:\n${link}`;
  const mail = `mailto:${encodeURIComponent(email)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(text)}`;
  return (
    <div className="space-y-4" data-testid="invitation-link">
      <p className="text-body text-ink">
        Send this link to {email}. It works for 7 days and is shown once: if you lose it,
        invite them again.
      </p>
      <p className="break-all rounded-field bg-plaster p-3 text-secondary text-ink">{link}</p>
      <div className="flex flex-wrap gap-2">
        <Button
          onClick={async () => {
            await navigator.clipboard.writeText(link);
            setCopied(true);
          }}
        >
          {copied ? (
            <Check aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          ) : (
            <Copy aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          )}
          {copied ? "Copied" : "Copy link"}
        </Button>
        <a
          className="inline-flex min-h-11 items-center rounded-field border border-edge bg-surface px-4 text-sm font-medium text-ink hover:bg-plaster focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
          href={mail}
        >
          Email this link
        </a>
      </div>
      <p className="text-secondary text-slate">
        Anyone with the link can accept for this email address, so share it only with them.
      </p>
    </div>
  );
}

export function InviteSheet({
  projectId,
  open,
  onOpenChange,
}: {
  projectId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const createInvitation = useCreateInvitation(projectId);
  const [created, setCreated] = useState<{ email: string; link: string } | null>(null);
  return (
    <Sheet
      open={open}
      onOpenChange={(next) => {
        if (!next) setCreated(null);
        onOpenChange(next);
      }}
      title={created ? "Invitation ready" : "Invite someone"}
    >
      {created ? (
        <InvitationLink {...created} />
      ) : (
        <MemberAccessForm
          submitLabel="Create invitation"
          failure="Could not create the invitation."
          onSubmit={async ({ expires_at, ...access }, email) => {
            // Only writable fields are sent; the generated type also lists read-only ones.
            const invitation = await createInvitation.mutateAsync({
              ...access,
              email,
              membership_expires_at: expires_at,
            } as unknown as InvitationCreate);
            if (!invitation.invitation_token) throw new Error("No link returned.");
            setCreated({
              email,
              link: `${window.location.origin}/invite/${invitation.invitation_token}`,
            });
          }}
        />
      )}
    </Sheet>
  );
}

type MemberDialog = { kind: "edit" | "remove"; member: Membership };

export function MembersList({
  projectId,
  canManage,
}: {
  projectId: string;
  canManage: boolean;
}) {
  const { data, isLoading, error } = useMembers(projectId);
  const updateMember = useUpdateMember(projectId);
  const revokeMember = useRevokeMember(projectId);
  const [dialog, setDialog] = useState<MemberDialog | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (isLoading) return <LoadingState label="Loading members…" />;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the members.")} />;
  // Removed members stay in the records; the audit log shows them.
  const members = data?.results.filter((member) => !member.revoked_at) ?? [];
  if (members.length === 0) return <EmptyState message="No members yet." />;
  const nameOf = (member: Membership) => member.display_name || member.user_email;

  return (
    <div className="space-y-3">
      <ActionError message={actionError} />
      <RowGroup aria-label="Members">
        {members.map((member) => (
          <ListRow
            key={member.id}
            title={
              <span className="flex flex-wrap items-center gap-2">
                <span className="break-words">{nameOf(member)}</span>
                <Badge variant={isExternalRole(member.role) ? "blueprint" : "neutral"}>
                  {ROLE_LABELS[member.role]}
                </Badge>
              </span>
            }
            subtitle={<span className="break-all">{member.user_email}</span>}
            trailing={
              canManage ? (
                <Menu>
                  <MenuTrigger asChild>
                    <Button
                      variant="ghost"
                      iconOnly
                      aria-label={`Options for ${nameOf(member)}`}
                    >
                      <MoreHorizontal
                        aria-hidden="true"
                        className="h-5 w-5"
                        strokeWidth={1.75}
                      />
                    </Button>
                  </MenuTrigger>
                  <MenuContent align="end">
                    <MenuItem onSelect={() => setDialog({ kind: "edit", member })}>
                      Change access
                    </MenuItem>
                    <MenuItem onSelect={() => setDialog({ kind: "remove", member })}>
                      Remove from project
                    </MenuItem>
                  </MenuContent>
                </Menu>
              ) : undefined
            }
          >
            {extraAccess(member) || member.expires_at || member.require_mfa ? (
              <p className="mt-0.5 text-secondary text-slate">
                {[
                  extraAccess(member),
                  member.require_mfa ? "Must use two-factor authentication" : null,
                  member.expires_at ? `Access ends ${formatDay(member.expires_at)}` : null,
                ]
                  .filter(Boolean)
                  .join(". ")}
              </p>
            ) : null}
          </ListRow>
        ))}
      </RowGroup>
      <Sheet
        open={dialog?.kind === "edit"}
        onOpenChange={(open) => {
          if (!open) setDialog(null);
        }}
        title={dialog ? `Access for ${nameOf(dialog.member)}` : "Access"}
      >
        {dialog ? (
          <MemberAccessForm
            key={dialog.member.id}
            member={dialog.member}
            submitLabel="Save access"
            failure="Could not change the access."
            onSubmit={async (body) => {
              await updateMember.mutateAsync({ memberId: dialog.member.id, body });
              setDialog(null);
            }}
          />
        ) : null}
      </Sheet>
      <ConfirmDialog
        open={dialog?.kind === "remove"}
        title={dialog ? `Remove ${nameOf(dialog.member)}?` : "Remove this member?"}
        description="They lose access to this project immediately. What they added stays."
        confirmLabel="Remove"
        pending={revokeMember.isPending}
        onCancel={() => setDialog(null)}
        onConfirm={async () => {
          if (!dialog) return;
          setActionError(null);
          try {
            await revokeMember.mutateAsync(dialog.member.id);
          } catch (err) {
            setActionError(apiErrorMessage(err, "Could not remove this member."));
          }
          setDialog(null);
        }}
      />
    </div>
  );
}

/** Invitations nobody has accepted yet; nothing is shown when there are none. */
export function InvitationsList({ projectId }: { projectId: string }) {
  const { data, error } = useInvitations(projectId);
  const revokeInvitation = useRevokeInvitation(projectId);
  const [target, setTarget] = useState<Invitation | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the invitations.")} />;
  const pending = (data?.results ?? []).filter(
    (invitation) => !invitation.accepted_at && !invitation.revoked_at,
  );
  if (pending.length === 0) return null;

  return (
    <section aria-labelledby="invitations-title" className="space-y-3">
      <h2 id="invitations-title" className="text-section-title font-[620] text-ink">
        Invited, not joined yet
      </h2>
      <ActionError message={actionError} />
      <RowGroup>
        {pending.map((invitation) => {
          const expired = new Date(invitation.expires_at) < new Date();
          return (
            <ListRow
              key={invitation.id}
              title={<span className="break-all">{invitation.email}</span>}
              subtitle={`${ROLE_LABELS[invitation.role]}, link ${
                expired ? "stopped working" : "works until"
              } ${formatDay(invitation.expires_at)}`}
              trailing={
                <Button
                  variant="ghost"
                  aria-label={`Cancel invitation for ${invitation.email}`}
                  onClick={() => setTarget(invitation)}
                >
                  Cancel
                </Button>
              }
            />
          );
        })}
      </RowGroup>
      <ConfirmDialog
        open={target !== null}
        title="Cancel this invitation?"
        description={`The link for ${target?.email ?? ""} stops working immediately.`}
        confirmLabel="Cancel invitation"
        cancelLabel="Keep it"
        pending={revokeInvitation.isPending}
        onCancel={() => setTarget(null)}
        onConfirm={async () => {
          if (!target) return;
          setActionError(null);
          try {
            await revokeInvitation.mutateAsync(target.id);
          } catch (err) {
            setActionError(apiErrorMessage(err, "Could not cancel this invitation."));
          }
          setTarget(null);
        }}
      />
    </section>
  );
}

export function MembersPage({ project }: { project: ProjectDetail }) {
  const membership = getMyMembership(project);
  const canManage = hasCapability(membership, "members.manage");
  const [inviting, setInviting] = useState(false);
  // ADR 0025: external members do not see the members page at all.
  if (isExternalRole(membership?.role))
    return <ForbiddenState message="Members are managed by the project owner." />;
  return (
    <div className="space-y-6">
      <PageHeader
        title="Members"
        subtitle={
          canManage
            ? "Who can open this project, and what they see."
            : "Who can open this project. Only an owner can change this."
        }
        actions={
          canManage ? <Button onClick={() => setInviting(true)}>Invite</Button> : undefined
        }
      />
      <MembersList projectId={project.id} canManage={canManage} />
      {canManage ? (
        <>
          <InvitationsList projectId={project.id} />
          <InviteSheet projectId={project.id} open={inviting} onOpenChange={setInviting} />
        </>
      ) : null}
    </div>
  );
}
