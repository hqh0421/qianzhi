import { apiDelete, apiGet, apiPatch, apiPost, csrfHeaders } from '@/lib/api'
import { publicApiUrl } from '@/lib/api-config'

export type WorkspaceSummary = {
  id: string
  name: string
}

export type WorkspaceWithRole = WorkspaceSummary & { role: string }
export type WorkspaceMember = { id: string; membershipId: string; name: string; email: string; role: string }
export type WorkspaceInvitation = { id: string; email: string; role: string; expiresAt: string; acceptedAt?: string; revokedAt?: string }
export type WorkspaceCapabilities = { role: string; capabilities: Record<string, boolean> }
export type WorkspaceAuditLog = {
  id: string
  action: string
  actor_id?: string | null
  resource_type: string
  resource_id?: string | null
  metadata?: Record<string, unknown>
  created_at: string
}
export type WorkspaceCurrentUser = { id: string; name: string; email: string }

export const workspacePaths = {
  authenticatedList: '/auth/workspaces',
  currentUser: '/auth/me',
  switchWorkspace: (workspaceId: string) => `/auth/switch-workspace?workspace_id=${encodeURIComponent(workspaceId)}`,
  members: (workspaceId: string) => `/auth/workspaces/${workspaceId}/members`,
  member: (workspaceId: string, membershipId: string) => `/auth/workspaces/${workspaceId}/members/${membershipId}`,
  transferOwner: (workspaceId: string, membershipId: string) => `/auth/workspaces/${workspaceId}/members/${membershipId}/transfer-owner`,
  capabilities: (workspaceId: string) => `/auth/workspaces/${workspaceId}/capabilities`,
  invitations: (workspaceId: string) => `/auth/workspaces/${workspaceId}/invitations`,
  invitation: (workspaceId: string, invitationId: string) => `/auth/workspaces/${workspaceId}/invitations/${invitationId}`,
  resendInvitation: (workspaceId: string, invitationId: string) => `/auth/workspaces/${workspaceId}/invitations/${invitationId}/resend`,
  leave: (workspaceId: string) => `/auth/workspaces/${workspaceId}/leave`,
  auditLogs: (workspaceId: string, search: string) => `/auth/workspaces/${workspaceId}/audit-logs?${search}`,
  auditExport: (workspaceId: string, search: string) => `/auth/workspaces/${workspaceId}/audit-logs/export?${search}`,
}

export function listAuthenticatedWorkspaces() {
  return apiGet<WorkspaceSummary[]>(workspacePaths.authenticatedList)
}

export function listWorkspaceSettings() {
  return apiGet<WorkspaceWithRole[]>(workspacePaths.authenticatedList)
}

export function getWorkspaceMembers(workspaceId: string) {
  return apiGet<{ members: WorkspaceMember[] }>(workspacePaths.members(workspaceId))
}

export function getWorkspaceCapabilities(workspaceId: string) {
  return apiGet<WorkspaceCapabilities>(workspacePaths.capabilities(workspaceId))
}

export function getWorkspaceCurrentUser() {
  return apiGet<WorkspaceCurrentUser>(workspacePaths.currentUser)
}

export function getWorkspaceInvitations(workspaceId: string) {
  return apiGet<{ invitations: WorkspaceInvitation[] }>(workspacePaths.invitations(workspaceId))
}

export function getWorkspaceAuditLogs(workspaceId: string, search: string) {
  return apiGet<{ logs: WorkspaceAuditLog[] }>(workspacePaths.auditLogs(workspaceId, search))
}

export function switchWorkspace(workspaceId: string) {
  return apiPost(workspacePaths.switchWorkspace(workspaceId))
}

export function createWorkspaceInvitation(workspaceId: string, input: { email: FormDataEntryValue | null; role: FormDataEntryValue | null }) {
  return apiPost<{ token: string }>(workspacePaths.invitations(workspaceId), input)
}

export function resendWorkspaceInvitation(workspaceId: string, invitationId: string) {
  return apiPost<{ token: string }>(workspacePaths.resendInvitation(workspaceId, invitationId))
}

export function transferWorkspaceOwner(workspaceId: string, membershipId: string) {
  return apiPost(workspacePaths.transferOwner(workspaceId, membershipId))
}

export function updateWorkspaceMemberRole(workspaceId: string, membershipId: string, role: string) {
  return apiPatch(workspacePaths.member(workspaceId, membershipId), { role })
}

export function leaveWorkspace(workspaceId: string) {
  return apiDelete(workspacePaths.leave(workspaceId))
}

export function revokeWorkspaceInvitation(workspaceId: string, invitationId: string) {
  return apiDelete(workspacePaths.invitation(workspaceId, invitationId))
}

export function removeWorkspaceMember(workspaceId: string, membershipId: string) {
  return apiDelete(workspacePaths.member(workspaceId, membershipId))
}

export function exportWorkspaceAuditLogs(workspaceId: string, search: string) {
  return fetch(publicApiUrl(workspacePaths.auditExport(workspaceId, search)), {
    method: 'POST',
    headers: {
      ...csrfHeaders(),
      ...(localStorage.getItem('qianzhi_workspace_id') ? { 'X-Workspace-ID': localStorage.getItem('qianzhi_workspace_id')! } : {}),
    },
    credentials: 'include',
  })
}
