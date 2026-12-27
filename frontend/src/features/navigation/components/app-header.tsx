"use client";

import { Menu as MenuIcon } from "lucide-react";
import Link from "next/link";
import type { RefObject } from "react";

import type { NavMembership } from "../nav.config";
import { AddMenu } from "./add-menu";
import { AvatarMenu } from "./avatar-menu";
import { Breadcrumbs } from "./breadcrumbs";

export function AppHeader({
  projectId,
  membership,
  user,
  onOpenMenu,
  onSignOut,
  menuButtonRef,
}: {
  projectId?: string | null;
  membership?: NavMembership | null;
  user?: { display_name?: string | null; email?: string | null } | null;
  onOpenMenu: () => void;
  onSignOut: () => void | Promise<void>;
  menuButtonRef?: RefObject<HTMLButtonElement | null>;
}) {
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-line bg-surface px-3 md:px-4 print:hidden">
      <button
        ref={menuButtonRef}
        type="button"
        aria-label="Open menu"
        onClick={onOpenMenu}
        className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-field text-ink hover:bg-plaster focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface lg:hidden"
      >
        <MenuIcon aria-hidden="true" className="h-6 w-6" strokeWidth={1.75} />
      </button>
      <Link
        href="/projects"
        className="hidden shrink-0 items-center rounded-field px-2 py-1 text-row-title font-semibold text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface lg:inline-flex"
      >
        Renovation Manager
      </Link>
      <div className="flex min-w-0 flex-1 items-center">
        <Breadcrumbs />
      </div>
      <div className="flex shrink-0 items-center gap-1 md:gap-2">
        {projectId ? (
          <div className="hidden md:flex">
            <AddMenu projectId={projectId} membership={membership} />
          </div>
        ) : null}
        <AvatarMenu user={user} membership={membership} onSignOut={onSignOut} />
      </div>
    </header>
  );
}
