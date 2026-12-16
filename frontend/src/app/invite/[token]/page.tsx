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

  if (!isLoading && preview && !error) {
    return (
      <main className="mx-auto max-w-xl p-4 sm:p-6">
        <AcceptInvitationForm token={token} preview={preview} signedInEmail={me?.email ?? null} />
      </main>
    );
  }
  return (
    <main className="mx-auto max-w-xl p-4 sm:p-6">
      <h1 className="text-xl font-semibold">Accept invitation</h1>
      <div className="mt-3">
        {isLoading ? (
          <LoadingState label="Loading invitation…" />
        ) : (
          <ErrorState
            message={
              error
                ? apiErrorMessage(error, "This invitation link is invalid or has expired.")
                : "This invitation link is invalid or has expired."
            }
          />
        )}
      </div>
    </main>
  );
}
