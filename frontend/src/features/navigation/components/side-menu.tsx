"use client";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { LogOut, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import Link from "next/link";
import type { RefObject } from "react";

import { cn } from "@/lib/utils";

import { SIGN_OUT_NAV_ITEM, type NavBadges, type VisibleNavGroup } from "../nav.config";
import { NavBadge } from "./nav-badge";
import { ProjectSwitcher } from "./project-switcher";

const itemBase =
  "flex min-h-11 w-full items-center gap-3 rounded-field border-l-2 px-3 text-secondary font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface motion-reduce:transition-none";
const activeItem = "border-blueprint bg-blueprint-tint text-blueprint";
const inactiveItem = "border-transparent text-ink hover:bg-plaster";

function SideNavContent({
  groups,
  badges = {},
  collapsed,
  onNavigate,
  onSignOut,
}: {
  groups: VisibleNavGroup[];
  badges?: NavBadges;
  collapsed: boolean;
  onNavigate?: () => void;
  onSignOut: () => void | Promise<void>;
}) {
  return (
    <nav aria-label="Project" className="flex flex-1 flex-col gap-4 overflow-y-auto">
      {groups.map((group) => (
        <div key={group.id} className="space-y-1">
          {collapsed ? null : (
            <p
              id={`nav-group-${group.id}`}
              className="px-3 text-caption font-medium text-slate"
            >
              {group.label}
            </p>
          )}
          <ul
            aria-labelledby={collapsed ? undefined : `nav-group-${group.id}`}
            aria-label={collapsed ? group.label : undefined}
            className="space-y-1"
          >
            {group.items.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.id}>
                  <Link
                    href={item.resolvedHref ?? "#"}
                    aria-current={item.active ? "page" : undefined}
                    title={collapsed ? item.resolvedLabel : undefined}
                    onClick={onNavigate}
                    className={cn(
                      itemBase,
                      item.active ? activeItem : inactiveItem,
                      collapsed && "justify-center px-0",
                    )}
                  >
                    <Icon
                      aria-hidden="true"
                      className="h-5 w-5 shrink-0"
                      strokeWidth={1.75}
                    />
                    <span className={collapsed ? "sr-only" : "truncate"}>
                      {item.resolvedLabel}
                    </span>
                    <NavBadge
                      count={badges[item.id]}
                      className={collapsed ? undefined : "ml-auto"}
                    />
                  </Link>
                </li>
              );
            })}
            {group.id === "account" ? (
              <li>
                <button
                  type="button"
                  title={collapsed ? SIGN_OUT_NAV_ITEM.label : undefined}
                  onClick={async () => {
                    onNavigate?.();
                    await onSignOut();
                  }}
                  className={cn(
                    itemBase,
                    inactiveItem,
                    collapsed && "justify-center px-0",
                  )}
                >
                  <LogOut
                    aria-hidden="true"
                    className="h-5 w-5 shrink-0"
                    strokeWidth={1.75}
                  />
                  <span className={collapsed ? "sr-only" : "truncate"}>
                    {SIGN_OUT_NAV_ITEM.label}
                  </span>
                </button>
              </li>
            ) : null}
          </ul>
        </div>
      ))}
    </nav>
  );
}

export function SideMenu({
  groups,
  badges,
  projectId,
  projectName,
  collapsed,
  onToggleCollapsed,
  drawerOpen,
  onDrawerOpenChange,
  onSignOut,
  returnFocusRef,
}: {
  groups: VisibleNavGroup[];
  badges?: NavBadges;
  projectId?: string | null;
  projectName?: string | null;
  collapsed: boolean;
  onToggleCollapsed: () => void;
  drawerOpen: boolean;
  onDrawerOpenChange: (open: boolean) => void;
  onSignOut: () => void | Promise<void>;
  returnFocusRef?: RefObject<HTMLElement | null>;
}) {
  return (
    <>
      <aside
        aria-label="Side menu"
        className={cn(
          "sticky top-14 hidden h-[calc(100vh-3.5rem)] shrink-0 flex-col gap-3 overflow-y-auto border-r border-line bg-surface p-3 lg:flex print:hidden",
          collapsed ? "w-16" : "w-60",
        )}
      >
        <ProjectSwitcher
          projectId={projectId}
          projectName={projectName}
          collapsed={collapsed}
        />
        <SideNavContent
          groups={groups}
          badges={badges}
          collapsed={collapsed}
          onSignOut={onSignOut}
        />
        <button
          type="button"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
          onClick={onToggleCollapsed}
          className={cn(itemBase, inactiveItem, collapsed && "justify-center px-0")}
        >
          {collapsed ? (
            <PanelLeftOpen
              aria-hidden="true"
              className="h-5 w-5 shrink-0"
              strokeWidth={1.75}
            />
          ) : (
            <PanelLeftClose
              aria-hidden="true"
              className="h-5 w-5 shrink-0"
              strokeWidth={1.75}
            />
          )}
          <span className={collapsed ? "sr-only" : "truncate"}>
            {collapsed ? "Expand sidebar" : "Collapse sidebar"}
          </span>
        </button>
      </aside>

      <DialogPrimitive.Root open={drawerOpen} onOpenChange={onDrawerOpenChange}>
        <DialogPrimitive.Portal>
          <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-ink/40 motion-safe:animate-menu-in" />
          <DialogPrimitive.Content
            data-testid="side-menu-drawer"
            onCloseAutoFocus={(event) => {
              if (returnFocusRef?.current) {
                event.preventDefault();
                returnFocusRef.current.focus();
              }
            }}
            className="fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col gap-3 overflow-y-auto border-r border-line bg-surface p-4 shadow-sheet focus:outline-none motion-safe:animate-menu-in"
          >
            <DialogPrimitive.Title className="sr-only">Navigation</DialogPrimitive.Title>
            <DialogPrimitive.Description className="sr-only">
              Main navigation
            </DialogPrimitive.Description>
            <div className="flex items-center justify-between gap-2">
              <Link
                href="/projects"
                onClick={() => onDrawerOpenChange(false)}
                className="rounded-field px-1 py-1 text-row-title font-semibold text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
              >
                Renovation Manager
              </Link>
              <DialogPrimitive.Close
                aria-label="Close menu"
                className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-field text-slate hover:bg-blueprint-tint hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
              >
                <X aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
              </DialogPrimitive.Close>
            </div>
            <ProjectSwitcher projectId={projectId} projectName={projectName} />
            <SideNavContent
              groups={groups}
              badges={badges}
              collapsed={false}
              onNavigate={() => onDrawerOpenChange(false)}
              onSignOut={onSignOut}
            />
          </DialogPrimitive.Content>
        </DialogPrimitive.Portal>
      </DialogPrimitive.Root>
    </>
  );
}
