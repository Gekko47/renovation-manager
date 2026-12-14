import { api, ApiError, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Project = components["schemas"]["Project"];
export type ProjectDetail = components["schemas"]["ProjectDetail"];
export type PatchedProject = components["schemas"]["PatchedProject"];
export type Membership = components["schemas"]["Membership"];
export type PatchedMembership = components["schemas"]["PatchedMembership"];
export type Invitation = components["schemas"]["Invitation"];
export type InvitationCreate = components["schemas"]["InvitationCreate"];
export type InvitationPreview = components["schemas"]["InvitationPreview"];
export type AuditEvent = components["schemas"]["AuditEvent"];
export type Role = components["schemas"]["RoleEnum"];
export type PriceBasis = components["schemas"]["PriceBasisEnum"];
export type AcceptInvitationBody = components["schemas"]["AcceptInvitation"];
export type MyMembership = components["schemas"]["MyMembership"];

/**
 * Generated `MyMembership` is fully typed, but the backend legitimately returns
 * `my_membership: null` when no member is resolved in context
 * (`ProjectDetailSerializer.get_my_membership`), so keep only that narrow guard.
 */
export function getMyMembership(project: ProjectDetail | null | undefined): MyMembership | null {
  return project?.my_membership ?? null;
}

export function hasCapability(membership: MyMembership | null | undefined, capability: string): boolean {
  return Boolean(membership?.capabilities.includes(capability));
}

export function projectCapabilities(project: ProjectDetail | null | undefined): string[] {
  return getMyMembership(project)?.capabilities ?? [];
}

export function apiErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    if (err.status === 429) return "Too many attempts. Please try again later.";
    const first = Object.values(err.details)[0]?.[0];
    return first ?? err.message ?? fallback;
  }
  return fallback;
}

export interface Paginated<T> {
  count: number;
  next?: string | null;
  previous?: string | null;
  results: T[];
}

export async function listProjects(): Promise<Paginated<Project>> {
  return unwrap<Paginated<Project>>(api.GET("/api/v1/projects/"));
}

export async function createProject(body: Project): Promise<ProjectDetail> {
  const created = await unwrap<Project>(api.POST("/api/v1/projects/", { body }));
  // Backend returns ProjectDetail (with my_membership) on 201; schema types it as Project.
  return created as unknown as ProjectDetail;
}

export async function getProject(id: string): Promise<ProjectDetail> {
  return unwrap<ProjectDetail>(api.GET("/api/v1/projects/{id}/", { params: { path: { id } } }));
}

export async function updateProject(id: string, body: PatchedProject): Promise<Project> {
  return unwrap<Project>(api.PATCH("/api/v1/projects/{id}/", { params: { path: { id } }, body }));
}

export async function archiveProject(id: string): Promise<ProjectDetail> {
  // Schema declares no requestBody for this action (request=None).
  return unwrap<ProjectDetail>(api.POST("/api/v1/projects/{id}/archive/", { params: { path: { id } } }));
}

export async function restoreProject(id: string): Promise<ProjectDetail> {
  return unwrap<ProjectDetail>(api.POST("/api/v1/projects/{id}/restore/", { params: { path: { id } } }));
}

export async function listMembers(projectId: string): Promise<Paginated<Membership>> {
  return unwrap<Paginated<Membership>>(
    api.GET("/api/v1/projects/{project_id}/members/", { params: { path: { project_id: projectId } } }),
  );
}

export async function updateMember(
  projectId: string,
  memberId: string,
  body: PatchedMembership,
): Promise<Membership> {
  return unwrap<Membership>(
    api.PATCH("/api/v1/projects/{project_id}/members/{id}/", {
      params: { path: { project_id: projectId, id: memberId } },
      body,
    }),
  );
}

export async function revokeMember(projectId: string, memberId: string): Promise<Membership> {
  return unwrap<Membership>(
    api.POST("/api/v1/projects/{project_id}/members/{id}/revoke/", {
      params: { path: { project_id: projectId, id: memberId } },
    }),
  );
}

export async function listInvitations(projectId: string): Promise<Paginated<Invitation>> {
  return unwrap<Paginated<Invitation>>(
    api.GET("/api/v1/projects/{project_id}/invitations/", { params: { path: { project_id: projectId } } }),
  );
}

export async function createInvitation(
  projectId: string,
  body: InvitationCreate,
): Promise<InvitationCreate> {
  return unwrap<InvitationCreate>(
    api.POST("/api/v1/projects/{project_id}/invitations/", {
      params: { path: { project_id: projectId } },
      body,
    }),
  );
}

export async function revokeInvitation(projectId: string, invitationId: string): Promise<Invitation> {
  return unwrap<Invitation>(
    api.POST("/api/v1/projects/{project_id}/invitations/{id}/revoke/", {
      params: { path: { project_id: projectId, id: invitationId } },
    }),
  );
}

export async function listAuditEvents(projectId: string): Promise<Paginated<AuditEvent>> {
  return unwrap<Paginated<AuditEvent>>(
    api.GET("/api/v1/projects/{project_id}/audit-events/", { params: { path: { project_id: projectId } } }),
  );
}

export async function getInvitationPreview(token: string): Promise<InvitationPreview> {
  return unwrap<InvitationPreview>(api.GET("/api/v1/invitations/{token}/", { params: { path: { token } } }));
}

export async function acceptInvitation(token: string, body: AcceptInvitationBody): Promise<Membership> {
  return unwrap<Membership>(
    api.POST("/api/v1/invitations/{token}/accept/", { params: { path: { token } }, body }),
  );
}
