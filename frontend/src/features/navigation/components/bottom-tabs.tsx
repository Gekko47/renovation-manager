"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

import {
  buildAddMenuItems,
  buildBottomTabs,
  isPathActive,
  type NavMembership,
} from "../nav.config";
import { AddMenu } from "./add-menu";

function TabLink({
  href,
  label,
  active,
  children,
}: {
  href: string;
  label: string;
  active: boolean;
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
      {children}
      <span className="max-w-full text-center leading-tight">{label}</span>
    </Link>
  );
}

/** Phone bottom tab bar (<768px): Stores, Items, centre add, Rooms, Home. */
export function BottomTabs({
  projectId,
  membership,
  pathname,
}: {
  projectId: string;
  membership: NavMembership | null | undefined;
  pathname: string;
}) {
  const tabs = buildBottomTabs(membership);
  const canAdd = buildAddMenuItems(membership).length > 0;
  if (tabs.length === 0) return null;
  const firstHalf = canAdd ? tabs.slice(0, 2) : tabs.slice(0, 2);
  const secondHalf = canAdd ? tabs.slice(2) : tabs.slice(2);

  return (
    <nav
      aria-label="Bottom navigation"
      className="fixed inset-x-0 bottom-0 z-30 flex items-stretch border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] md:hidden print:hidden"
    >
      {firstHalf.map((tab) => {
        const Icon = tab.icon;
        const href = tab.href(projectId);
        return (
          <TabLink
            key={tab.id}
            href={href}
            label={tab.label}
            active={isPathActive(pathname, href, tab.exact)}
          >
            <Icon aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          </TabLink>
        );
      })}
      {canAdd ? (
        <div className="flex min-h-tabbar min-w-14 flex-1 items-center justify-center px-1">
          <AddMenu projectId={projectId} membership={membership} presentation="sheet" />
        </div>
      ) : null}
      {secondHalf.map((tab) => {
        const Icon = tab.icon;
        const href = tab.href(projectId);
        return (
          <TabLink
            key={tab.id}
            href={href}
            label={tab.label}
            active={isPathActive(pathname, href, tab.exact)}
          >
            <Icon aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          </TabLink>
        );
      })}
    </nav>
  );
}
