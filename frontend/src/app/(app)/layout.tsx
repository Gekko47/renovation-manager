import type { ReactNode } from "react";

import { AuthGuard } from "@/components/auth-guard";
import { AppShell } from "@/features/navigation";

export default function AppGroupLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <AuthGuard>
      <AppShell>{children}</AppShell>
    </AuthGuard>
  );
}
