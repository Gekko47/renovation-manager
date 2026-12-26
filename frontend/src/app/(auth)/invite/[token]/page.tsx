"use client";

import { AuthCard } from "@/components/auth-layout";
import { useMe } from "@/components/auth-guard";
import { ErrorState, LoadingState } from "@/components/ui/states";
import {
  AcceptInvitationForm,
  apiErrorMessage,
  useInvitationPreview,
} from "@/features/projects";
import { useRouteParams } from "@/lib/route-params";

const INVALID = "This invitation link is invalid or has expired.";

export default function InvitePage() {
  const { token } = useRouteParams();
  const { data: preview, isLoading, error } = useInvitationPreview(token);
  const { data: me } = useMe();

  if (preview && !error) {
    return (
      <AcceptInvitationForm
        token={token}
        preview={preview}
        signedInEmail={me?.email ?? null}
      />
    );
  }
  return (
    <AuthCard title="Accept invitation">
      {isLoading ? (
        <LoadingState label="Loading invitation…" rows={1} />
      ) : (
        <ErrorState
          title="This link does not work"
          message={`${error ? apiErrorMessage(error, INVALID) : INVALID} Ask the project owner for a new one.`}
        />
      )}
    </AuthCard>
  );
}
