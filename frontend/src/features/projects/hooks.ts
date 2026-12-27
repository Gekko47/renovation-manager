"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  acceptInvitation,
  archiveProject,
  createInvitation,
  createProject,
  getInvitationPreview,
  getProject,
  listAuditEvents,
  listInvitations,
  listMembers,
  listProjects,
  restoreProject,
  revokeInvitation,
  revokeMember,
  updateMember,
  updateProject,
  type AcceptInvitationBody,
  type InvitationCreate,
  type PatchedMembership,
  type PatchedProject,
  type Project,
} from "./api";

export const projectKeys = {
  list: ["projects"] as const,
  detail: (id: string) => ["projects", id] as const,
  members: (id: string) => ["projects", id, "members"] as const,
  invitations: (id: string) => ["projects", id, "invitations"] as const,
  audit: (id: string) => ["projects", id, "audit-events"] as const,
  invitationPreview: (token: string) => ["invitations", token] as const,
};

export function useProjects() {
  return useQuery({ queryKey: projectKeys.list, queryFn: listProjects });
}

export function useProject(id: string) {
  return useQuery({
    queryKey: projectKeys.detail(id),
    queryFn: () => getProject(id),
    enabled: Boolean(id),
  });
}

export function useMembers(projectId: string) {
  return useQuery({
    queryKey: projectKeys.members(projectId),
    queryFn: () => listMembers(projectId),
    enabled: Boolean(projectId),
  });
}

export function useInvitations(projectId: string) {
  return useQuery({
    queryKey: projectKeys.invitations(projectId),
    queryFn: () => listInvitations(projectId),
    enabled: Boolean(projectId),
  });
}

export function useAuditEvents(projectId: string, enabled = true) {
  return useQuery({
    queryKey: projectKeys.audit(projectId),
    queryFn: () => listAuditEvents(projectId),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useInvitationPreview(token: string) {
  return useQuery({
    queryKey: projectKeys.invitationPreview(token),
    queryFn: () => getInvitationPreview(token),
    enabled: Boolean(token),
  });
}

export function useCreateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Project) => createProject(body),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: projectKeys.list }),
  });
}

export function useUpdateProject(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: PatchedProject) => updateProject(id, body),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: projectKeys.detail(id) });
      void queryClient.invalidateQueries({ queryKey: projectKeys.list });
    },
  });
}

export function useArchiveProject(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => archiveProject(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: projectKeys.detail(id) });
      void queryClient.invalidateQueries({ queryKey: projectKeys.list });
    },
  });
}

export function useRestoreProject(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => restoreProject(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: projectKeys.detail(id) });
      void queryClient.invalidateQueries({ queryKey: projectKeys.list });
    },
  });
}

export function useUpdateMember(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ memberId, body }: { memberId: string; body: PatchedMembership }) =>
      updateMember(projectId, memberId, body),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: projectKeys.members(projectId) });
      void queryClient.invalidateQueries({ queryKey: projectKeys.detail(projectId) });
    },
  });
}

export function useRevokeMember(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (memberId: string) => revokeMember(projectId, memberId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: projectKeys.members(projectId) });
      void queryClient.invalidateQueries({ queryKey: projectKeys.detail(projectId) });
    },
  });
}

export function useCreateInvitation(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: InvitationCreate) => createInvitation(projectId, body),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: projectKeys.invitations(projectId) }),
  });
}

export function useRevokeInvitation(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (invitationId: string) => revokeInvitation(projectId, invitationId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: projectKeys.invitations(projectId) }),
  });
}

export function useAcceptInvitation(token: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: AcceptInvitationBody) => acceptInvitation(token, body),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: projectKeys.list });
    },
  });
}
