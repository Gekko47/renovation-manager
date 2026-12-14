"use client";

import { use } from "react";

import { useMe } from "@/components/auth-guard";
import {
  AcceptInvitationForm,
  apiErrorMessage,
  ErrorState,
  LoadingState,
  useInvitationPreview,
} from "@/features/projects";

export default function InvitePage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const { data: preview, isLoading, error } = useInvitationPreview(token);
  const { data: me } = useMe();

  return (
    <main className="mx-auto max-w-xl p-4 sm:p-6">
      {isLoading ? (
        <LoadingState label="Loading invitation…" />
      ) : error ? (
        <ErrorState message={apiErrorMessage(error, "This invitation link is invalid or has expired.")} />
      ) : preview ? (
        <AcceptInvitationForm token={token} preview={preview} signedInEmail={me?.email ?? null} />
      ) : (
        <ErrorState message="This invitation link is invalid or has expired." />
      )}
    </main>
  );
}
