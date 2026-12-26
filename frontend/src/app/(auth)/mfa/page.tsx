import { Suspense } from "react";

import { MfaForm } from "@/components/mfa-form";
import { LoadingState } from "@/components/ui/states";

export default function MfaPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <MfaForm />
    </Suspense>
  );
}
