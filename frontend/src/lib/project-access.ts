import type { components } from "@/lib/api/schema";

export type MyMembershipLike = components["schemas"]["MyMembership"];

type ProjectMembershipCarrier =
  | { my_membership?: components["schemas"]["MyMembership"] | null }
  | null
  | undefined;

/**
 * Generated `MyMembership` is fully typed, but the backend legitimately returns
 * `my_membership: null` when no member is resolved in context
 * (`ProjectDetailSerializer.get_my_membership`), so keep only that narrow guard.
 */
export function getMyMembership(project: ProjectMembershipCarrier): MyMembershipLike | null {
  return project?.my_membership ?? null;
}

export function hasCapability(
  membership: MyMembershipLike | { capabilities?: readonly string[] } | null | undefined,
  capability: string,
): boolean {
  return Boolean(membership?.capabilities?.includes(capability));
}

export function projectCapabilities(project: ProjectMembershipCarrier): string[] {
  return getMyMembership(project)?.capabilities ?? [];
}

/** External (builder/viewer) members use the ADR 0025 capability-driven portal. */
export function isExternalRole(role: string | null | undefined): boolean {
  return role === "builder" || role === "viewer";
}
