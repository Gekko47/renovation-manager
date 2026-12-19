import { matchRoute } from "@/lib/route-params";

import { routeTitle } from "./nav.config";

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

export interface BreadcrumbNames {
  projectName?: string | null;
  roomName?: string | null;
  requirementId?: string | null;
  requirementName?: string | null;
  requirementRoomId?: string | null;
  requirementRoomName?: string | null;
  optionName?: string | null;
  supplierName?: string | null;
  visitSupplierName?: string | null;
  visitDate?: string | null;
  orderReference?: string | null;
  revisionName?: string | null;
  isExternal?: boolean;
}

const PROJECTS_CRUMB: BreadcrumbItem = { label: "Projects", href: "/projects" };

function terminal(items: BreadcrumbItem[]): BreadcrumbItem[] {
  return items.map((item, index) =>
    index === items.length - 1 ? { label: item.label } : item,
  );
}

function projectBase(id: string | undefined): string {
  return id ? `/projects/${id}` : "/projects";
}

function itemsLabel(names: BreadcrumbNames): string {
  return names.isExternal ? "Approved selections" : "Renovation items";
}

function projectCrumbs(
  projectId: string | undefined,
  names: BreadcrumbNames,
): { base: string; crumbs: BreadcrumbItem[] } {
  const base = projectBase(projectId);
  return {
    base,
    crumbs: [
      PROJECTS_CRUMB,
      {
        label: names.projectName?.trim() || "Project",
        href: base,
      },
    ],
  };
}

function requirementTrail(
  projectId: string | undefined,
  reqId: string | undefined,
  names: BreadcrumbNames,
): BreadcrumbItem[] {
  const { base, crumbs } = projectCrumbs(projectId, names);
  const itemLabel = names.requirementName?.trim() || "Renovation item";
  const itemHref = reqId ? `${base}/requirements/${reqId}` : `${base}/requirements`;
  const hasRoom =
    Boolean(names.requirementRoomId) || Boolean(names.requirementRoomName);
  if (hasRoom) {
    const roomId = names.requirementRoomId ?? undefined;
    return [
      ...crumbs,
      { label: "Rooms", href: `${base}/rooms` },
      {
        label: names.requirementRoomName?.trim() || "Room",
        href: roomId ? `${base}/rooms/${roomId}` : `${base}/rooms`,
      },
      { label: itemLabel, href: itemHref },
    ];
  }
  return [
    ...crumbs,
    { label: itemsLabel(names), href: `${base}/requirements` },
    { label: itemLabel, href: itemHref },
  ];
}

function staticTrail(
  projectId: string | undefined,
  names: BreadcrumbNames,
  label: string,
  hrefSuffix: string,
): BreadcrumbItem[] {
  const { base, crumbs } = projectCrumbs(projectId, names);
  return [...crumbs, { label, href: `${base}/${hrefSuffix}` }];
}

/**
 * Pure breadcrumb builder covering every one of the 30 exported route shapes.
 * The hook supplies names read from the TanStack Query cache (never new
 * requests); unknown/not-yet-loaded names fall back to route labels/params.
 */
export function buildBreadcrumbs(
  pathname: string,
  params: Record<string, string> = {},
  names: BreadcrumbNames = {},
): BreadcrumbItem[] {
  const match = matchRoute(pathname);
  if (!match) return [];
  const resolvedParams = { ...match.params, ...params };
  const projectId = resolvedParams.id;
  const base = projectBase(projectId);
  const title = routeTitle(match.pattern);

  switch (match.pattern) {
    case "/":
    case "/projects/":
      return [];
    case "/account/":
      return [{ label: "Account" }];
    case "/change-password/":
    case "/invite/{token}/":
    case "/login/":
    case "/mfa/":
    case "/reset-password/":
    case "/reset-password/confirm/":
      return [{ label: title ?? "Renovation Manager" }];
    case "/projects/{id}/":
      return terminal(projectCrumbs(projectId, names).crumbs);
    case "/projects/{id}/audit/":
      return terminal(staticTrail(projectId, names, "Audit log", "audit"));
    case "/projects/{id}/budget/":
      return terminal(staticTrail(projectId, names, "Budget", "budget"));
    case "/projects/{id}/capture/":
      return terminal(
        staticTrail(
          projectId,
          names,
          title ?? "Capture a product",
          "capture",
        ),
      );
    case "/projects/{id}/files/":
      return terminal(staticTrail(projectId, names, "Files", "files"));
    case "/projects/{id}/members/":
      return terminal(staticTrail(projectId, names, "Members", "members"));
    case "/projects/{id}/options/{optId}/": {
      const optId = resolvedParams.optId;
      const optionLabel =
        names.optionName?.trim() || title || "Alternative";
      const optionCrumb: BreadcrumbItem = {
        label: optionLabel,
        href: optId ? `${base}/options/${optId}` : `${base}/requirements`,
      };
      if (names.requirementId || names.requirementName) {
        const reqTrail = requirementTrail(
          projectId,
          names.requirementId ?? undefined,
          names,
        );
        return terminal([...reqTrail, optionCrumb]);
      }
      const { crumbs } = projectCrumbs(projectId, names);
      return terminal([
        ...crumbs,
        { label: itemsLabel(names), href: `${base}/requirements` },
        optionCrumb,
      ]);
    }
    case "/projects/{id}/orders/":
      return terminal(staticTrail(projectId, names, "Orders", "orders"));
    case "/projects/{id}/orders/{oid}/": {
      const oid = resolvedParams.oid;
      return terminal([
        ...staticTrail(projectId, names, "Orders", "orders"),
        {
          label: names.orderReference?.trim() || title || "Order",
          href: oid ? `${base}/orders/${oid}` : `${base}/orders`,
        },
      ]);
    }
    case "/projects/{id}/requirements/":
      return terminal([
        ...projectCrumbs(projectId, names).crumbs,
        { label: itemsLabel(names), href: `${base}/requirements` },
      ]);
    case "/projects/{id}/requirements/{reqId}/":
      return terminal(
        requirementTrail(projectId, resolvedParams.reqId, names),
      );
    case "/projects/{id}/requirements/{reqId}/compare/":
      return terminal([
        ...requirementTrail(projectId, resolvedParams.reqId, names),
        {
          label: title ?? "Compare",
          href: `${base}/requirements/${resolvedParams.reqId ?? ""}/compare`,
        },
      ]);
    case "/projects/{id}/rooms/":
      return terminal([
        ...projectCrumbs(projectId, names).crumbs,
        { label: title ?? "Rooms", href: `${base}/rooms` },
      ]);
    case "/projects/{id}/rooms/{roomId}/": {
      const roomId = resolvedParams.roomId;
      return terminal([
        ...projectCrumbs(projectId, names).crumbs,
        { label: "Rooms", href: `${base}/rooms` },
        {
          label: names.roomName?.trim() || title || "Room",
          href: roomId ? `${base}/rooms/${roomId}` : `${base}/rooms`,
        },
      ]);
    }
    case "/projects/{id}/schedules/":
      return terminal(
        staticTrail(projectId, names, "Schedules", "schedules"),
      );
    case "/projects/{id}/schedules/{revId}/": {
      const revId = resolvedParams.revId;
      return terminal([
        ...staticTrail(projectId, names, "Schedules", "schedules"),
        {
          label: names.revisionName?.trim() || title || "Revision",
          href: revId ? `${base}/schedules/${revId}` : `${base}/schedules`,
        },
      ]);
    }
    case "/projects/{id}/settings/":
      return terminal(staticTrail(projectId, names, "Settings", "settings"));
    case "/projects/{id}/suppliers/":
      return terminal(staticTrail(projectId, names, "Stores", "suppliers"));
    case "/projects/{id}/suppliers/{sid}/": {
      const sid = resolvedParams.sid;
      return terminal([
        ...staticTrail(projectId, names, "Stores", "suppliers"),
        {
          label: names.supplierName?.trim() || title || "Store",
          href: sid ? `${base}/suppliers/${sid}` : `${base}/suppliers`,
        },
      ]);
    }
    case "/projects/{id}/visits/":
      return terminal(
        staticTrail(projectId, names, "Store visits", "visits"),
      );
    case "/projects/{id}/visits/{vid}/": {
      const vid = resolvedParams.vid;
      const supplier = names.visitSupplierName?.trim();
      const date = names.visitDate?.trim();
      const label =
        supplier && date
          ? `${supplier}, ${date}`
          : supplier || date || title || "Store visit";
      return terminal([
        ...staticTrail(projectId, names, "Store visits", "visits"),
        {
          label,
          href: vid ? `${base}/visits/${vid}` : `${base}/visits`,
        },
      ]);
    }
    default:
      return title ? [{ label: title }] : [];
  }
}

/** Client-side trail shortening: max four crumbs with middle ellipsis. */
export function displayBreadcrumbs(
  items: BreadcrumbItem[],
): Array<BreadcrumbItem | { ellipsis: true }> {
  if (items.length <= 4) return items;
  return [items[0]!, { ellipsis: true }, ...items.slice(-2)];
}
