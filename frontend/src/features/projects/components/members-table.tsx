"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

import { apiErrorMessage, type Membership } from "../api";
import { useInvitations, useMembers, useRevokeInvitation, useRevokeMember } from "../hooks";
import { ChangeMemberForm } from "./change-member-form";
import { ConfirmDialog } from "./confirm-dialog";
import { EmptyState, ErrorState, LoadingState } from "./states";

function flagText(member: Membership): string {
  const flags: string[] = [];
  if (member.can_approve) flags.push("can approve");
  if (member.can_view_prices) flags.push("can view prices");
  if (member.can_view_budget) flags.push("can view budget");
  if (member.can_view_orders) flags.push("can view orders");
  return flags.length ? flags.join(", ") : "no extra permissions";
}

export function MembersTable({
  projectId,
  canManageMembers,
}: {
  projectId: string;
  canManageMembers: boolean;
}) {
  const { data, isLoading, error } = useMembers(projectId);
  const revokeMember = useRevokeMember(projectId);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<Membership | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (isLoading) return <LoadingState label="Loading members…" />;
  if (error) return <ErrorState message={apiErrorMessage(error, "Could not load members.")} />;
  if (!data || data.results.length === 0) return <EmptyState message="No members yet." />;

  return (
    <div className="space-y-3">
      {actionError ? (
        <p role="alert" className="text-sm text-red-700">
          {actionError}
        </p>
      ) : null}
      {/* Stacked cards at all widths: usable at 360px without horizontal scrolling. */}
      <ul className="space-y-3">
        {data.results.map((member) => (
          <li key={member.id}>
            <Card>
              <dl className="space-y-1 text-sm">
                <div>
                  <dt className="font-medium">Name</dt>
                  <dd>{member.display_name}</dd>
                </div>
                <div>
                  <dt className="font-medium">Email</dt>
                  <dd className="break-all">{member.user_email}</dd>
                </div>
                <div>
                  <dt className="font-medium">Role</dt>
                  <dd>{member.role}</dd>
                </div>
                <div>
                  <dt className="font-medium">Permissions</dt>
                  <dd>{flagText(member)}</dd>
                </div>
                <div>
                  <dt className="font-medium">Expires</dt>
                  <dd>{member.expires_at ? new Date(member.expires_at).toLocaleString() : "Never"}</dd>
                </div>
              </dl>
              {canManageMembers ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    aria-expanded={editingId === member.id}
                    onClick={() => setEditingId(editingId === member.id ? null : member.id)}
                  >
                    Change role or permissions
                  </Button>
                  <Button variant="destructive" size="sm" onClick={() => setRevokeTarget(member)}>
                    Revoke access
                  </Button>
                </div>
              ) : null}
              {canManageMembers && editingId === member.id ? (
                <ChangeMemberForm projectId={projectId} member={member} onDone={() => setEditingId(null)} />
              ) : null}
            </Card>
          </li>
        ))}
      </ul>

      <ConfirmDialog
        open={Boolean(revokeTarget)}
        title="Revoke this member's access?"
        description={
          revokeTarget
            ? `${revokeTarget.user_email} will immediately lose access to this project and their next request will be denied. Their past contributions remain in the audit log.`
            : ""
        }
        confirmLabel="Revoke access"
        pending={revokeMember.isPending}
        onCancel={() => setRevokeTarget(null)}
        onConfirm={async () => {
          if (!revokeTarget) return;
          setActionError(null);
          try {
            await revokeMember.mutateAsync(revokeTarget.id);
            setRevokeTarget(null);
          } catch (err) {
            setRevokeTarget(null);
            setActionError(apiErrorMessage(err, "Could not revoke this member."));
          }
        }}
      />
    </div>
  );
}

export function InvitationsList({
  projectId,
  canManageMembers,
}: {
  projectId: string;
  canManageMembers: boolean;
}) {
  const { data, isLoading, error } = useInvitations(projectId);
  const revokeInvitation = useRevokeInvitation(projectId);
  const [revokeId, setRevokeId] = useState<string | null>(null);
  const [revokeEmail, setRevokeEmail] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

  if (!canManageMembers) return null;
  if (isLoading) return <LoadingState label="Loading invitations…" />;
  if (error) return <ErrorState message={apiErrorMessage(error, "Could not load invitations.")} />;
  if (!data || data.results.length === 0) return <EmptyState message="No invitations yet." />;

  const pending = data.results.filter((inv) => !inv.accepted_at && !inv.revoked_at);
  if (pending.length === 0) return <EmptyState message="No pending invitations." />;

  return (
    <div className="space-y-3">
      <h3 className="font-semibold">Pending invitations</h3>
      {actionError ? (
        <p role="alert" className="text-sm text-red-700">
          {actionError}
        </p>
      ) : null}
      <ul className="space-y-3">
        {pending.map((invitation) => (
          <li key={invitation.id}>
            <Card>
              <p className="text-sm">
                <span className="font-medium">{invitation.email}</span> — role: {invitation.role}
              </p>
              <p className="mt-1 text-sm text-neutral-600">
                Expires: {new Date(invitation.expires_at).toLocaleString()}
              </p>
              <div className="mt-2">
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={() => {
                    setRevokeId(invitation.id);
                    setRevokeEmail(invitation.email);
                  }}
                >
                  Revoke invitation
                </Button>
              </div>
            </Card>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={Boolean(revokeId)}
        title="Revoke this invitation?"
        description={`The invitation link for ${revokeEmail} will stop working immediately. That person will not be able to join this project with this link.`}
        confirmLabel="Revoke invitation"
        pending={revokeInvitation.isPending}
        onCancel={() => setRevokeId(null)}
        onConfirm={async () => {
          if (!revokeId) return;
          setActionError(null);
          try {
            await revokeInvitation.mutateAsync(revokeId);
            setRevokeId(null);
          } catch (err) {
            setRevokeId(null);
            setActionError(apiErrorMessage(err, "Could not revoke this invitation."));
          }
        }}
      />
    </div>
  );
}
