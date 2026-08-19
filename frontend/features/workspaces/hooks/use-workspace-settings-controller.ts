import { type FormEvent, useEffect, useMemo, useState } from 'react'
import {
  createWorkspaceInvitation,
  exportWorkspaceAuditLogs,
  getWorkspaceAuditLogs,
  getWorkspaceCapabilities,
  getWorkspaceCurrentUser,
  getWorkspaceInvitations,
  getWorkspaceMembers,
  leaveWorkspace as leaveWorkspaceRequest,
  listWorkspaceSettings,
  removeWorkspaceMember,
  resendWorkspaceInvitation,
  revokeWorkspaceInvitation,
  switchWorkspace,
  transferWorkspaceOwner,
  updateWorkspaceMemberRole,
  type WorkspaceAuditLog,
  type WorkspaceCurrentUser,
  type WorkspaceInvitation,
  type WorkspaceMember,
  type WorkspaceWithRole,
} from '@/features/workspaces/api/workspaces'
import {
  buildWorkspaceAuditSearch,
  filterWorkspaceMembers,
  getPendingWorkspaceInvitations,
  safeWorkspaceDownloadName,
  workspaceRoles,
} from '@/features/workspaces/model/workspace-settings'
import type { WorkspaceConfirmation } from '@/features/workspaces/components/workspace-confirmation-dialog'

type Options = {
  onLeaveWorkspace: () => void
}

export function useWorkspaceSettingsController({ onLeaveWorkspace }: Options) {
  const [workspaces, setWorkspaces] = useState<WorkspaceWithRole[]>([])
  const [workspaceId, setWorkspaceId] = useState('')
  const [members, setMembers] = useState<WorkspaceMember[]>([])
  const [invitations, setInvitations] = useState<WorkspaceInvitation[]>([])
  const [capabilities, setCapabilities] = useState<Record<string, boolean>>({})
  const [auditLogs, setAuditLogs] = useState<WorkspaceAuditLog[]>([])
  const [auditAction, setAuditAction] = useState('')
  const [auditResourceType, setAuditResourceType] = useState('')
  const [section, setSection] = useState<'members' | 'security'>('members')
  const [workspaceMenuOpen, setWorkspaceMenuOpen] = useState(false)
  const [memberQuery, setMemberQuery] = useState('')
  const [notice, setNotice] = useState('')
  const [token, setToken] = useState('')
  const [invitationUrl, setInvitationUrl] = useState('')
  const [invitationWorkspaceId, setInvitationWorkspaceId] = useState('')
  const [currentUser, setCurrentUser] = useState<WorkspaceCurrentUser | null>(null)
  const [confirmation, setConfirmation] = useState<WorkspaceConfirmation | null>(null)
  const [confirming, setConfirming] = useState(false)
  const current = useMemo(() => workspaces.find(workspace => workspace.id === workspaceId), [workspaces, workspaceId])
  const canManageMembers = Boolean(capabilities['workspace.member.manage'])
  const canTransferOwner = Boolean(capabilities['workspace.owner.transfer'])
  const canRemoveMembers = current?.role === 'owner'
  const canReadAudit = Boolean(capabilities['audit.read'])
  const visibleMembers = useMemo(() => filterWorkspaceMembers(members, memberQuery), [memberQuery, members])
  const pendingInvitations = useMemo(() => getPendingWorkspaceInvitations(invitations), [invitations])

  const auditSearch = (limit: number) => buildWorkspaceAuditSearch(limit, auditAction, auditResourceType)

  const load = async (id = localStorage.getItem('qianzhi_workspace_id') || '') => {
    const list = await listWorkspaceSettings()
    setWorkspaces(list)
    const selected = id || list[0]?.id || ''
    setWorkspaceId(selected)
    if (!selected) return

    const [memberReply, capabilityReply, me] = await Promise.all([
      getWorkspaceMembers(selected),
      getWorkspaceCapabilities(selected),
      getWorkspaceCurrentUser(),
    ])
    setMembers(memberReply.members)
    setCapabilities(capabilityReply.capabilities || {})
    setCurrentUser(me)

    if (capabilityReply.capabilities?.['workspace.member.manage']) {
      const invitationReply = await getWorkspaceInvitations(selected)
      setInvitations(invitationReply.invitations)
    } else {
      setInvitations([])
    }
    if (section === 'security' && capabilityReply.capabilities?.['audit.read']) {
      const auditReply = await getWorkspaceAuditLogs(selected, auditSearch(50))
      setAuditLogs(auditReply.logs)
    } else {
      setAuditLogs([])
    }
  }

  useEffect(() => {
    load().catch(() => setNotice('工作区信息加载失败，请稍后重试。'))
  }, [section, auditAction, auditResourceType])

  const switchTo = async (id: string) => {
    // Invitation tokens are scoped to their source workspace. Do not keep a
    // usable token visible after the administrator switches workspaces.
    setToken('')
    setInvitationUrl('')
    setInvitationWorkspaceId('')
    await switchWorkspace(id)
    localStorage.setItem('qianzhi_workspace_id', id)
    await load(id)
  }

  const invite = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const reply = await createWorkspaceInvitation(workspaceId, {
      email: form.get('email'),
      role: form.get('role'),
    })
    setToken(reply.token)
    setInvitationUrl(`${window.location.origin}/invitations/accept?token=${encodeURIComponent(reply.token)}`)
    setInvitationWorkspaceId(workspaceId)
    setNotice('邀请已创建。请将下方接受链接发给受邀邮箱；对方登录后即可接受。')
    formElement.reset()
    await load(workspaceId)
  }

  const resendInvitation = async (invitation: WorkspaceInvitation) => {
    const reply = await resendWorkspaceInvitation(workspaceId, invitation.id)
    setToken(reply.token)
    setInvitationUrl(`${window.location.origin}/invitations/accept?token=${encodeURIComponent(reply.token)}`)
    setInvitationWorkspaceId(workspaceId)
    setNotice(`已生成 ${invitation.email} 的新邀请链接，旧链接已失效。`)
    await load(workspaceId)
  }

  const requestRevokeInvitation = (invitation: WorkspaceInvitation) => {
    setConfirmation({
      title: '撤销邀请',
      description: `撤销后，${invitation.email} 将无法使用当前邀请链接加入工作区。`,
      confirmLabel: '确认撤销',
      onConfirm: async () => {
        await revokeWorkspaceInvitation(workspaceId, invitation.id)
        await load(workspaceId)
      },
    })
  }

  const transfer = async (member: WorkspaceMember) => {
    setConfirmation({
      title: '移交工作区所有权',
      description: `将所有权移交给 ${member.name} 后，你会降为管理员，且不能直接撤回此操作。`,
      confirmLabel: '确认移交',
      onConfirm: async () => {
        await transferWorkspaceOwner(workspaceId, member.membershipId)
        setNotice(`已将所有权转移给 ${member.name}`)
        await load(workspaceId)
      },
    })
  }

  const changeMemberRole = async (member: WorkspaceMember, role: string) => {
    try {
      await updateWorkspaceMemberRole(workspaceId, member.membershipId, role)
      setNotice(`已将 ${member.name} 的角色更新为${workspaceRoles[role] || role}。`)
      await load(workspaceId)
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : '角色更新失败，请稍后重试。')
    }
  }

  const requestRemoveMember = (member: WorkspaceMember) => {
    setConfirmation({
      title: '移除成员',
      description: `移除 ${member.name} 后，对方将立即失去此工作区的访问权限。`,
      confirmLabel: '确认移除',
      onConfirm: async () => {
        await removeWorkspaceMember(workspaceId, member.membershipId)
        await load(workspaceId)
      },
    })
  }

  const leaveWorkspace = async () => {
    setConfirmation({
      title: '退出工作区',
      description: '退出后将无法访问其中的资源，除非管理员再次邀请你加入。',
      confirmLabel: '确认退出',
      onConfirm: async () => {
        await leaveWorkspaceRequest(workspaceId)
        localStorage.removeItem('qianzhi_workspace_id')
        onLeaveWorkspace()
      },
    })
  }

  const exportAuditLogs = async () => {
    try {
      const response = await exportWorkspaceAuditLogs(workspaceId, auditSearch(10_000))
      if (!response.ok) throw new Error(`导出失败 (${response.status})`)
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `审计日志-${safeWorkspaceDownloadName(current?.name)}-${new Date().toISOString().slice(0, 10)}.csv`
      anchor.click()
      URL.revokeObjectURL(url)
      setNotice('审计日志 CSV 已开始下载。')
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : '审计日志导出失败，请稍后重试。')
    }
  }

  const executeConfirmation = async () => {
    if (!confirmation) return
    setConfirming(true)
    try {
      await confirmation.onConfirm()
      setConfirmation(null)
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : '操作失败，请稍后重试。')
    } finally {
      setConfirming(false)
    }
  }

  return {
    auditAction,
    auditLogs,
    auditResourceType,
    canManageMembers,
    canReadAudit,
    canRemoveMembers,
    canTransferOwner,
    cancelConfirmation: () => setConfirmation(null),
    changeMemberRole,
    confirmation,
    confirming,
    current,
    currentUser,
    executeConfirmation,
    exportAuditLogs,
    invitationUrl,
    invite,
    leaveWorkspace,
    memberQuery,
    members,
    notice,
    pendingInvitations,
    requestRemoveMember,
    requestRevokeInvitation,
    resendInvitation,
    section,
    setAuditAction,
    setAuditResourceType,
    setMemberQuery,
    setSection,
    setWorkspaceMenuOpen,
    showInvitationUrl: Boolean(token && invitationWorkspaceId === workspaceId),
    switchTo,
    transfer,
    visibleMembers,
    workspaceId,
    workspaceMenuOpen,
    workspaces,
  }
}
