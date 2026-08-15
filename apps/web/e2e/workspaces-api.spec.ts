import { expect, test } from '@playwright/test'
import { workspacePaths } from '@/features/workspaces/api/workspaces'

test('keeps the authenticated workspace list path unchanged', () => {
  expect(workspacePaths.authenticatedList).toBe('/auth/workspaces')
})

test('keeps workspace settings member and invitation paths unchanged', () => {
  expect(workspacePaths.currentUser).toBe('/auth/me')
  expect(workspacePaths.switchWorkspace('workspace/id')).toBe('/auth/switch-workspace?workspace_id=workspace%2Fid')
  expect(workspacePaths.members('workspace-1')).toBe('/auth/workspaces/workspace-1/members')
  expect(workspacePaths.member('workspace-1', 'membership-1')).toBe('/auth/workspaces/workspace-1/members/membership-1')
  expect(workspacePaths.transferOwner('workspace-1', 'membership-1'))
    .toBe('/auth/workspaces/workspace-1/members/membership-1/transfer-owner')
  expect(workspacePaths.capabilities('workspace-1')).toBe('/auth/workspaces/workspace-1/capabilities')
  expect(workspacePaths.invitations('workspace-1')).toBe('/auth/workspaces/workspace-1/invitations')
  expect(workspacePaths.resendInvitation('workspace-1', 'invitation-1'))
    .toBe('/auth/workspaces/workspace-1/invitations/invitation-1/resend')
  expect(workspacePaths.leave('workspace-1')).toBe('/auth/workspaces/workspace-1/leave')
})

test('keeps audit list and export query strings unchanged', () => {
  const search = 'limit=50&action=workspace.created'
  expect(workspacePaths.auditLogs('workspace-1', search))
    .toBe('/auth/workspaces/workspace-1/audit-logs?limit=50&action=workspace.created')
  expect(workspacePaths.auditExport('workspace-1', search))
    .toBe('/auth/workspaces/workspace-1/audit-logs/export?limit=50&action=workspace.created')
})
