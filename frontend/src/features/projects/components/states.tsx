import Link from "next/link";
import type { ReactNode } from "react";

export { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";

/** Stands in for a whole page, so its title is the page heading. */
function Blocked({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div role="alert" className="rounded-card border border-rust bg-rust-tint p-4">
      <h1 className="font-semibold text-rust">{title}</h1>
      <div className="mt-1 text-secondary text-rust">{children}</div>
    </div>
  );
}

export function ForbiddenState({
  message = "Your role in this project does not include this page.",
}: {
  message?: string;
}) {
  return (
    <Blocked title="You cannot see this">
      <p>{message}</p>
    </Blocked>
  );
}

/** The owner asks for two-factor authentication and it is not set up yet. */
export function MfaNeededState() {
  return (
    <Blocked title="Set up two-factor authentication first">
      <p>The owner of this project asks everyone with your access to use it.</p>
      <Link
        className="inline-flex min-h-11 items-center underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
        href="/account"
      >
        Set it up in your account
      </Link>
    </Blocked>
  );
}

export function NotFoundState() {
  return (
    <Blocked title="Project not found">
      <p>The owner may have archived it, or you are no longer a member.</p>
      <Link
        className="inline-flex min-h-11 items-center underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
        href="/projects"
      >
        Back to your projects
      </Link>
    </Blocked>
  );
}
