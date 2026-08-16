import { expect, test } from '@playwright/test'
import {
  buildWorkspaceAuditSearch,
  filterWorkspaceMembers,
  formatWorkspaceAuditTime,
  getPendingWorkspaceInvitations,
  safeWorkspaceDownloadName,
  workspaceAuditActionLabel,
  workspaceAuditResourceLabel,
  workspaceRoles,
} from '@/features/workspaces/model/workspace-settings'
import type { WorkspaceInvitation, WorkspaceMember } from '@/features/workspaces/api/workspaces'

test.describe('workspace settings pure model', () => {
  test('keeps role and audit label fallbacks', () => {
    expect(workspaceRoles).toEqual({ owner: '所有者', admin: '管理员', editor: '编辑者', member: '成员', viewer: '观察者' })
    expect(workspaceAuditActionLabel('workspace.member.added')).toBe('添加成员')
    expect(workspaceAuditActionLabel('custom.action')).toBe('custom.action')
    expect(workspaceAuditResourceLabel('workspace_invitation')).toBe('邀请')
    expect(workspaceAuditResourceLabel('custom_resource')).toBe('custom_resource')
  })

  test('preserves audit query names and optional filters', () => {
    expect(buildWorkspaceAuditSearch(50, '', '')).toBe('limit=50')
    expect(buildWorkspaceAuditSearch(10_000, 'workflow.run', 'workspace member')).toBe(
      'limit=10000&action=workflow.run&resource_type=workspace+member',
    )
  })

  test('filters members and pending invitations without mutating source arrays', () => {
    const members = [
      { id: '1', membershipId: 'm1', name: 'Alice Zhang', email: 'ALICE@example.test', role: 'member' },
      { id: '2', membershipId: 'm2', name: 'Bob Li', email: 'bob@example.test', role: 'viewer' },
    ] satisfies WorkspaceMember[]
    const invitations = [
      { id: '1', email: 'pending@example.test', role: 'member', expiresAt: '2026-08-20' },
      { id: '2', email: 'accepted@example.test', role: 'member', expiresAt: '2026-08-20', acceptedAt: '2026-08-16' },
      { id: '3', email: 'revoked@example.test', role: 'member', expiresAt: '2026-08-20', revokedAt: '2026-08-16' },
    ] satisfies WorkspaceInvitation[]

    expect(filterWorkspaceMembers(members, ' alice ')).toEqual([members[0]])
    expect(filterWorkspaceMembers(members, '')).toBe(members)
    expect(getPendingWorkspaceInvitations(invitations)).toEqual([invitations[0]])
    expect(invitations).toHaveLength(3)
  })

  test('keeps time and safe download name fallbacks', () => {
    expect(formatWorkspaceAuditTime()).toBe('-')
    expect(formatWorkspaceAuditTime('not-a-date')).toBe('not-a-date')
    expect(safeWorkspaceDownloadName()).toBe('当前工作区')
    expect(safeWorkspaceDownloadName('A/B:C*D?E"F<G>H|I')).toBe('A_B_C_D_E_F_G_H_I')
    expect(safeWorkspaceDownloadName('x'.repeat(80))).toHaveLength(60)
  })
})
