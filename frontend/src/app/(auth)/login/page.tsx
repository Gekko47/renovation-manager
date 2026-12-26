import { Suspense } from "react";

import { LoginForm } from "@/components/login-form";
import { LoadingState } from "@/components/ui/states";

export default function LoginPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading sign-in…" />}>
      <LoginForm />
    </Suspense>
  );
}
