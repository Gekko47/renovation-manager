import type { ReactNode } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { TwoFactorGate } from "@/features/account";
import { AppShell } from "@/features/navigation";

export default function AppGroupLayout({ children }: { children: ReactNode }) {
  return (
    <AuthGuard>
      <TwoFactorGate>
        <AppShell>{children}</AppShell>
      </TwoFactorGate>
    </AuthGuard>
  );
}
