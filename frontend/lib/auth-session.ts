import { apiGet, apiPost } from '@/lib/api'

export interface AuthUser {
  id: string
  email: string
  name: string
  avatar?: string | null
  is_active: boolean
  is_platform_operator?: boolean
  created_at?: string | null
}

export interface AuthWorkspace {
  id: string
  name?: string
  slug?: string
  role?: string
}

export interface AuthReply {
  access_token: string
  refresh_token: string
  user: AuthUser
  workspaces: AuthWorkspace[]
}

export const DEFAULT_AUTHENTICATED_PATH = '/chat/new'

export function persistAuthenticatedWorkspace(reply: Pick<AuthReply, 'workspaces'>) {
  // Token persistence is owned by HttpOnly cookies. Remove legacy browser-readable tokens.
  localStorage.removeItem('qianzhi_auth_token')
  localStorage.removeItem('qianzhi_refresh_token')
  const currentWorkspace = localStorage.getItem('qianzhi_workspace_id')
  if (!currentWorkspace || !reply.workspaces.some(workspace => workspace.id === currentWorkspace)) {
    if (reply.workspaces[0]) localStorage.setItem('qianzhi_workspace_id', reply.workspaces[0].id)
    else localStorage.removeItem('qianzhi_workspace_id')
  }
}

export function clearClientSession() {
  localStorage.removeItem('qianzhi_auth_token')
  localStorage.removeItem('qianzhi_refresh_token')
  localStorage.removeItem('qianzhi_workspace_id')
}

export function safeNextPath(value: string | null, fallback = DEFAULT_AUTHENTICATED_PATH) {
  if (!value || value === '/' || !value.startsWith('/') || value.startsWith('//') || value.startsWith('/login')) return fallback
  return value
}

export async function getCurrentUser(signal?: AbortSignal) {
  return apiGet<AuthUser>('/auth/me', { auth: 'optional', signal })
}

export async function getAuthenticatedWorkspaces(signal?: AbortSignal) {
  return apiGet<AuthWorkspace[]>('/auth/workspaces', { auth: 'required', signal })
}

export async function logout() {
  try {
    await apiPost('/auth/logout')
  } catch {
    // Local logout must still complete when the API is unavailable or the session already expired.
  } finally {
    clearClientSession()
  }
}
