"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

import {
  buildBottomTabs,
  canAdd,
  isPathActive,
  type NavBadges,
  type NavMembership,
} from "../nav.config";
import { AddButton } from "./add-button";
import { NavBadge } from "./nav-badge";

function TabLink({
  href,
  label,
  active,
  badge,
  children,
}: {
  href: string;
  label: string;
  active: boolean;
  badge?: number;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex min-h-tabbar min-w-11 flex-1 flex-col items-center justify-center gap-0.5 px-1 text-caption leading-tight focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface",
        active ? "font-medium text-blueprint" : "text-slate",
      )}
    >
      <span className="relative">
        {children}
        <NavBadge count={badge} className="absolute -right-3 -top-2" />
      </span>
      <span className="max-w-full text-center leading-tight">{label}</span>
    </Link>
  );
}

/** Phone bottom tab bar (<768px): Rooms, Items, centre add, Photos, Stores. */
export function BottomTabs({
  projectId,
  membership,
  pathname,
  badges = {},
}: {
  projectId: string;
  membership: NavMembership | null | undefined;
  pathname: string;
  /** A count beside a tab, by its id; zero shows nothing. */
  badges?: NavBadges;
}) {
  const tabs = buildBottomTabs(membership);
  if (tabs.length === 0) return null;
  const link = (tab: (typeof tabs)[number]) => {
    const Icon = tab.icon;
    const href = tab.href(projectId);
    return (
      <TabLink
        key={tab.id}
        href={href}
        label={tab.label}
        active={isPathActive(pathname, href, tab.exact)}
        badge={badges[tab.id]}
      >
        <Icon aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
      </TabLink>
    );
  };

  return (
    <nav
      aria-label="Bottom navigation"
      className="fixed inset-x-0 bottom-0 z-30 flex items-stretch border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] md:hidden print:hidden"
    >
      {tabs.slice(0, 2).map(link)}
      {canAdd(membership) ? (
        <div className="flex min-h-tabbar min-w-14 flex-1 items-center justify-center px-1">
          <AddButton membership={membership} large />
        </div>
      ) : null}
      {tabs.slice(2).map(link)}
    </nav>
  );
}
