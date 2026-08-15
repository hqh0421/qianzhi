import { apiGet } from '@/lib/api'

export type WorkspaceSummary = {
  id: string
  name: string
}

export const workspacePaths = {
  authenticatedList: '/auth/workspaces',
}

export function listAuthenticatedWorkspaces() {
  return apiGet<WorkspaceSummary[]>(workspacePaths.authenticatedList)
}
