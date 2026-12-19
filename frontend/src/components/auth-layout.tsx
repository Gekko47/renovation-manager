import type { ReactNode } from "react";

/**
 * Shell-free auth layout (login, MFA, reset, invitation, change password).
 * Provides the skip-link target and background; U3 adds the wordmark/card
 * composition. Forced password change stays outside the app shell.
 */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main
      id="main-content"
      tabIndex={-1}
      className="min-h-screen bg-plaster focus:outline-none"
    >
      {children}
    </main>
  );
}
