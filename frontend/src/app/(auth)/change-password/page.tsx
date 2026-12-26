import { Suspense } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { ChangePasswordForm } from "@/components/change-password-form";
import { LoadingState } from "@/components/ui/states";

export default function ChangePasswordPage() {
  return (
    <AuthGuard>
      <Suspense fallback={<LoadingState />}>
        <ChangePasswordForm />
      </Suspense>
    </AuthGuard>
  );
}
