import { Suspense } from "react";

import { MfaForm } from "@/components/mfa-form";

export default function MfaPage() {
  return (
    <div className="mx-auto max-w-md p-4 sm:p-6">
      <Suspense fallback={<p className="text-sm">Loading…</p>}>
        <MfaForm />
      </Suspense>
    </div>
  );
}
