import { Suspense } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ChangePasswordForm } from "@/components/change-password-form";

export default function ChangePasswordPage() {
  return (
    <AuthGuard>
      <main className="mx-auto flex min-h-screen max-w-4xl items-center px-5 py-12 sm:px-8">
        <Suspense fallback={<p className="text-sm">Loading…</p>}>
          <ChangePasswordForm />
        </Suspense>
      </main>
    </AuthGuard>
  );
}
