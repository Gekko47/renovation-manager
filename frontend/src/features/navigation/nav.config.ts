import {
  CalendarRange,
  Camera,
  CircleUser,
  ClipboardList,
  Folder,
  History,
  LayoutDashboard,
  LayoutGrid,
  LogOut,
  MapPinCheck,
  Package,
  Settings,
  Store,
  Users,
  Wallet,
  type LucideIcon,
} from "lucide-react";

import { hasCapability, isExternalRole } from "@/lib/project-access";

export interface NavMembership {
  role?: string | null;
  capabilities?: readonly string[];
}

export type NavSurface = "sidebar" | "drawer" | "bottom";

export interface NavItemConfig {
  id: string;
  label: string;
  externalLabel?: string;
  icon: LucideIcon;
  href: (projectId: string) => string;
  capabilities?: readonly string[];
  exact?: boolean;
  surfaces: readonly NavSurface[];
  bottomLabel?: string;
  externalBottomLabel?: string;
}

export interface NavGroupConfig {
  id: string;
  label: string;
  items: readonly NavItemConfig[];
}

export interface BottomTabConfig {
  id: string;
  label: string;
  icon: LucideIcon;
  href: (projectId: string) => string;
  exact?: boolean;
}

export interface AddMenuConfig {
  id: string;
  label: string;
  icon: LucideIcon;
  href: (projectId: string) => string;
  capabilities: readonly string[];
}

export interface RouteMetadata {
  pattern: string;
  title: string;
}

const base = (projectId: string) => `/projects/${projectId}`;

/** Side menu destinations (UX plan section 4.2 / ADR 0025 external variant). */
export const NAV_GROUPS: readonly NavGroupConfig[] = [
  {
    id: "plan",
    label: "Plan",
    items: [
      {
        id: "rooms",
        label: "Rooms",
        icon: LayoutGrid,
        href: (projectId) => `${base(projectId)}/rooms`,
        surfaces: ["sidebar", "drawer", "bottom"],
        bottomLabel: "Rooms",
      },
      {
        id: "items",
        label: "Renovation items",
        externalLabel: "Approved selections",
        icon: ClipboardList,
        href: (projectId) => `${base(projectId)}/requirements`,
        surfaces: ["sidebar", "drawer", "bottom"],
        bottomLabel: "Items",
        externalBottomLabel: "Approved selections",
      },
      {
        id: "stores",
        label: "Stores",
        icon: Store,
        href: (projectId) => `${base(projectId)}/suppliers`,
        capabilities: ["internal.view"],
        surfaces: ["sidebar", "drawer"],
      },
      {
        id: "visits",
        label: "Store visits",
        icon: MapPinCheck,
        href: (projectId) => `${base(projectId)}/visits`,
        capabilities: ["internal.view"],
        surfaces: ["sidebar", "drawer", "bottom"],
        bottomLabel: "Stores",
      },
    ],
  },
  {
    id: "money",
    label: "Money",
    items: [
      {
        id: "budget",
        label: "Budget",
        icon: Wallet,
        href: (projectId) => `${base(projectId)}/budget`,
        capabilities: ["budget.view"],
        surfaces: ["sidebar", "drawer"],
      },
      {
        id: "orders",
        label: "Orders",
        icon: Package,
        href: (projectId) => `${base(projectId)}/orders`,
        capabilities: ["orders.view"],
        surfaces: ["sidebar", "drawer"],
      },
      {
        id: "schedules",
        label: "Schedules",
        icon: CalendarRange,
        href: (projectId) => `${base(projectId)}/schedules`,
        capabilities: ["schedules.view"],
        surfaces: ["sidebar", "drawer"],
      },
    ],
  },
  {
    id: "project",
    label: "Project",
    items: [
      {
        id: "overview",
        label: "Overview",
        icon: LayoutDashboard,
        href: (projectId) => base(projectId),
        exact: true,
        surfaces: ["sidebar", "drawer", "bottom"],
        bottomLabel: "Home",
      },
      {
        id: "files",
        label: "Files",
        icon: Folder,
        href: (projectId) => `${base(projectId)}/files`,
        surfaces: ["sidebar", "drawer"],
      },
      {
        id: "members",
        label: "Members",
        icon: Users,
        href: (projectId) => `${base(projectId)}/members`,
        capabilities: ["members.manage"],
        surfaces: ["sidebar", "drawer"],
      },
      {
        id: "settings",
        label: "Settings",
        icon: Settings,
        href: (projectId) => `${base(projectId)}/settings`,
        capabilities: ["project.manage"],
        surfaces: ["sidebar", "drawer"],
      },
      {
        id: "audit",
        label: "Audit log",
        icon: History,
        href: (projectId) => `${base(projectId)}/audit`,
        capabilities: ["audit.view"],
        surfaces: ["sidebar", "drawer"],
      },
    ],
  },
] as const;

export const ACCOUNT_NAV_ITEMS: readonly NavItemConfig[] = [
  {
    id: "account",
    label: "Account settings",
    icon: CircleUser,
    href: () => "/account",
    exact: true,
    surfaces: ["sidebar", "drawer"],
  },
] as const;

export const SIGN_OUT_NAV_ITEM = {
  id: "sign-out",
  label: "Sign out",
  icon: LogOut,
} as const;

export const PROJECTS_NAV_ITEM: NavItemConfig = {
  id: "projects",
  label: "Projects",
  icon: LayoutDashboard,
  href: () => "/projects",
  exact: true,
  surfaces: ["sidebar", "drawer"],
};

/** Bottom tab order for phones (<768px): Stores, Items, +, Rooms, Home. */
export const BOTTOM_TAB_ORDER = ["visits", "items", "rooms", "overview"] as const;

export const ADD_MENU_ITEMS: readonly AddMenuConfig[] = [
  {
    id: "store-visit",
    label: "Store visit",
    icon: MapPinCheck,
    href: (projectId) => `${base(projectId)}/visits`,
    capabilities: ["catalog.write", "internal.view"],
  },
  {
    id: "product-photo",
    label: "Product photo",
    icon: Camera,
    href: (projectId) => `${base(projectId)}/capture`,
    capabilities: ["catalog.write"],
  },
  {
    id: "renovation-item",
    label: "Renovation item",
    icon: ClipboardList,
    href: (projectId) => `${base(projectId)}/requirements`,
    capabilities: ["catalog.write"],
  },
  {
    id: "room",
    label: "Room",
    icon: LayoutGrid,
    href: (projectId) => `${base(projectId)}/rooms`,
    capabilities: ["catalog.write"],
  },
  {
    id: "store",
    label: "Store",
    icon: Store,
    href: (projectId) => `${base(projectId)}/suppliers`,
    capabilities: ["catalog.write", "internal.view"],
  },
] as const;

/**
 * Route metadata for all 30 exported route shapes. Breadcrumbs, navigation
 * active state, AddMenu and default landing all read this shared shape table.
 */
export const ROUTE_METADATA: readonly RouteMetadata[] = [
  { pattern: "/", title: "Home" },
  { pattern: "/account/", title: "Account" },
  { pattern: "/change-password/", title: "Change your password" },
  { pattern: "/invite/{token}/", title: "Accept invitation" },
  { pattern: "/login/", title: "Sign in" },
  { pattern: "/mfa/", title: "Two-factor verification" },
  { pattern: "/projects/", title: "Projects" },
  { pattern: "/projects/{id}/", title: "Overview" },
  { pattern: "/projects/{id}/audit/", title: "Audit log" },
  { pattern: "/projects/{id}/budget/", title: "Budget" },
  { pattern: "/projects/{id}/capture/", title: "Capture a product" },
  { pattern: "/projects/{id}/files/", title: "Files" },
  { pattern: "/projects/{id}/members/", title: "Members" },
  { pattern: "/projects/{id}/options/{optId}/", title: "Alternative" },
  { pattern: "/projects/{id}/orders/", title: "Orders" },
  { pattern: "/projects/{id}/orders/{oid}/", title: "Order" },
  { pattern: "/projects/{id}/requirements/", title: "Renovation items" },
  { pattern: "/projects/{id}/requirements/{reqId}/", title: "Renovation item" },
  { pattern: "/projects/{id}/requirements/{reqId}/compare/", title: "Compare" },
  { pattern: "/projects/{id}/rooms/", title: "Rooms" },
  { pattern: "/projects/{id}/rooms/{roomId}/", title: "Room" },
  { pattern: "/projects/{id}/schedules/", title: "Schedules" },
  { pattern: "/projects/{id}/schedules/{revId}/", title: "Revision" },
  { pattern: "/projects/{id}/settings/", title: "Settings" },
  { pattern: "/projects/{id}/suppliers/", title: "Stores" },
  { pattern: "/projects/{id}/suppliers/{sid}/", title: "Store" },
  { pattern: "/projects/{id}/visits/", title: "Store visits" },
  { pattern: "/projects/{id}/visits/{vid}/", title: "Store visit" },
  { pattern: "/reset-password/", title: "Reset your password" },
  { pattern: "/reset-password/confirm/", title: "Choose a new password" },
] as const;

export function routeTitle(pattern: string | null | undefined): string | undefined {
  return ROUTE_METADATA.find((route) => route.pattern === pattern)?.title;
}

export function resolveNavLabel(
  item: Pick<NavItemConfig, "label" | "externalLabel">,
  membership: NavMembership | null | undefined,
): string {
  if (isExternalRole(membership?.role) && item.externalLabel) {
    return item.externalLabel;
  }
  return item.label;
}

export function resolveBottomLabel(
  item: Pick<NavItemConfig, "label" | "externalLabel" | "bottomLabel" | "externalBottomLabel">,
  membership: NavMembership | null | undefined,
): string {
  if (isExternalRole(membership?.role) && item.externalBottomLabel) {
    return item.externalBottomLabel;
  }
  return item.bottomLabel ?? resolveNavLabel(item, membership);
}

export function itemIsVisible(
  item: Pick<NavItemConfig, "capabilities">,
  membership: NavMembership | null | undefined,
): boolean {
  if (!item.capabilities || item.capabilities.length === 0) return true;
  if (!membership) return false;
  const view = {
    role: membership.role,
    capabilities: membership.capabilities ?? [],
  };
  return item.capabilities.every((capability) => hasCapability(view, capability));
}

export interface VisibleNavGroup {
  id: string;
  label: string;
  items: VisibleNavItem[];
}

export interface VisibleNavItem extends NavItemConfig {
  resolvedLabel: string;
  resolvedHref?: string;
  active: boolean;
}

export function isPathActive(
  pathname: string,
  href: string,
  exact = false,
): boolean {
  const normalizedPath = (pathname || "/").replace(/\/+$/, "") || "/";
  const normalizedHref = href.replace(/\/+$/, "") || "/";
  if (normalizedPath === normalizedHref) return true;
  if (exact) return false;
  return normalizedPath.startsWith(`${normalizedHref}/`);
}

export function buildNavGroups({
  membership,
  projectId,
  pathname,
}: {
  membership: NavMembership | null | undefined;
  projectId?: string | null;
  pathname: string;
}): VisibleNavGroup[] {
  const groups: VisibleNavGroup[] = [];
  if (projectId) {
    for (const group of NAV_GROUPS) {
      const items: VisibleNavItem[] = group.items
        .filter((item) => itemIsVisible(item, membership))
        .map((item) => {
          const href = item.href(projectId);
          return {
            ...item,
            resolvedLabel: resolveNavLabel(item, membership),
            resolvedHref: href,
            active: isPathActive(pathname, href, item.exact),
          };
        });
      if (items.length > 0) {
        groups.push({ id: group.id, label: group.label, items });
      }
    }
  } else {
    const href = PROJECTS_NAV_ITEM.href("");
    groups.push({
      id: "projects",
      label: "Projects",
      items: [
        {
          ...PROJECTS_NAV_ITEM,
          resolvedLabel: PROJECTS_NAV_ITEM.label,
          resolvedHref: href,
          active: isPathActive(pathname, href, PROJECTS_NAV_ITEM.exact),
        },
      ],
    });
  }
  const accountItems: VisibleNavItem[] = ACCOUNT_NAV_ITEMS.map((item) => {
    const href = item.href("");
    return {
      ...item,
      resolvedLabel: item.label,
      resolvedHref: href,
      active: isPathActive(pathname, href, item.exact),
    };
  });
  groups.push({ id: "account", label: "Account", items: accountItems });
  return groups;
}

export function buildBottomTabs(
  membership: NavMembership | null | undefined,
): BottomTabConfig[] {
  const byId = new Map<string, NavItemConfig>();
  for (const group of NAV_GROUPS) {
    for (const item of group.items) byId.set(item.id, item);
  }
  return BOTTOM_TAB_ORDER.flatMap((id) => {
    const item = byId.get(id);
    if (!item || !itemIsVisible(item, membership)) return [];
    return [
      {
        id: item.id,
        label: resolveBottomLabel(item, membership),
        icon: item.icon,
        href: item.href,
        exact: item.exact,
      },
    ];
  });
}

export function buildAddMenuItems(
  membership: NavMembership | null | undefined,
): AddMenuConfig[] {
  if (!membership) return [];
  if (isExternalRole(membership.role)) return [];
  const view = {
    role: membership.role,
    capabilities: membership.capabilities ?? [],
  };
  if (!hasCapability(view, "catalog.write")) return [];
  return ADD_MENU_ITEMS.filter((item) =>
    item.capabilities.every((capability) => hasCapability(view, capability)),
  );
}
