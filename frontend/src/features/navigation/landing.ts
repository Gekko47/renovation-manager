import type { NavMembership } from "./nav.config";

export const REMEMBERED_TABS = ["rooms", "stores", "items", "photos", "home"] as const;
export type RememberedTab = (typeof REMEMBERED_TABS)[number];

export type ProjectLandingInput = {
  projectId: string;
  viewportWidth: number;
  membership: NavMembership | null | undefined;
  rememberedTab?: string | null;
};

function tabPath(projectId: string, tab: RememberedTab): string {
  const base = `/projects/${projectId}`;
  switch (tab) {
    case "stores":
      return `${base}/visits`;
    case "items":
      return `${base}/requirements`;
    case "photos":
      return `${base}/files`;
    case "home":
      return base;
    default:
      return `${base}/rooms`;
  }
}

export function isRememberedTab(value: unknown): value is RememberedTab {
  return (
    typeof value === "string" &&
    (REMEMBERED_TABS as readonly string[]).includes(value)
  );
}

/**
 * Pure default-landing helper (U2-T6 / Q-02):
 * - external members (builder/viewer) always land on Approved selections;
 * - phones (<768px) open the last remembered valid tab of this device;
 * - everything else opens Rooms, where every plan starts (ADR 0071).
 * Deep links are never redirected through this helper.
 */
export function defaultProjectLanding({
  projectId,
  viewportWidth,
  membership,
  rememberedTab,
}: ProjectLandingInput): string {
  const role = membership?.role;
  if (role === "builder" || role === "viewer") {
    return `/projects/${projectId}/requirements`;
  }
  const capabilities = membership?.capabilities ?? [];
  const canInternalView = capabilities.includes("internal.view");
  if (viewportWidth < 768) {
    if (isRememberedTab(rememberedTab)) {
      if (rememberedTab !== "stores" || canInternalView) {
        return tabPath(projectId, rememberedTab);
      }
    }
  }
  return `/projects/${projectId}/rooms`;
}

/** Map a project pathname onto a remembered bottom-tab id. */
export function tabForProjectPath(
  pathname: string,
  projectId: string,
): RememberedTab | null {
  const normalized = (pathname || "/").replace(/\/+$/, "") || "/";
  const projectBase = `/projects/${projectId}`;
  if (normalized === projectBase) return "home";
  const suffix = normalized.startsWith(`${projectBase}/`)
    ? normalized.slice(projectBase.length + 1)
    : "";
  const first = suffix.split("/")[0];
  if (first === "rooms") return "rooms";
  if (first === "visits") return "stores";
  if (first === "requirements") return "items";
  if (first === "files") return "photos";
  return null;
}
