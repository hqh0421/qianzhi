'use client'

import { FormEvent, useEffect, useMemo, useState } from 'react'
import { useRouter } from 'next/navigation'
import { AlertTriangle, ChevronDown, Copy, Download, X } from 'lucide-react'
import { apiDelete, apiGet, apiPatch, apiPost, csrfHeaders } from '@/lib/api'
import { publicApiUrl } from '@/lib/api-config'
import './workspace.css'

type Workspace = { id: string; name: string; role: string }
type Member = { id: string; membershipId: string; name: string; email: string; role: string }
type Invitation = { id: string; email: string; role: string; expiresAt: string; acceptedAt?: string; revokedAt?: string }
type Capabilities = { role: string; capabilities: Record<string, boolean> }
type AuditLog = {
  id: string
  action: string
  actor_id?: string | null
  resource_type: string
  resource_id?: string | null
  metadata?: Record<string, unknown>
  created_at: string
}
type CurrentUser = { id: string; name: string; email: string }
type Confirmation = {
  title: string
  description: string
  confirmLabel: string
  onConfirm: () => Promise<void>
}

const roles: Record<string, string> = { owner: '所有者', admin: '管理员', editor: '编辑者', member: '成员', viewer: '观察者' }
const auditActionLabels: Record<string, string> = {
  'auth.password_reset_requested': '请求重置密码',
  'auth.password_reset_completed': '完成重置密码',
  'auth.password_changed': '修改密码',
  'auth.profile_updated': '更新个人资料',
  'auth.session_revoked': '撤销登录会话',
  'workspace.created': '创建工作区',
  'workspace.switched': '切换工作区',
  'workspace.member.added': '添加成员',
  'workspace.member.role_changed': '修改成员角色',
  'workspace.member.left': '退出工作区',
  'workspace.member.removed': '移除成员',
  'workspace.owner.transferred': '转移所有权',
  'workspace.invitation.created': '创建邀请',
  'workspace.invitation.accepted': '接受邀请',
  'workspace.invitation.resent': '重新发送邀请',
  'workspace.invitation.revoked': '撤销邀请',
  'workflow.saved': '保存工作流',
  'workflow.deleted': '删除工作流',
  'workflow.run': '运行工作流',
  'conversation.created': '创建会话',
  'conversation.message_added': '发送会话消息',
  'conversation.deleted': '删除会话',
  'model.config.saved': '保存模型配置',
  'model.catalog.saved': '保存模型目录',
  'model.default.changed': '切换默认模型',
  'model.status.changed': '更新模型启用状态',
  'knowledge_base.created': '创建知识库',
  'knowledge_base.updated': '更新知识库',
  'knowledge_base.deleted': '删除知识库',
  'knowledge_base.reindex_requested': '请求批量重建索引',
  'knowledge_base.process_rule_updated': '更新知识库处理规则',
  'knowledge_document.uploaded': '上传知识库文档',
  'knowledge_document.created': '创建手工文档',
  'knowledge_document.deleted': '删除知识库文档',
  'knowledge_document.reindexed': '重建文档索引',
  'audit.exported': '导出审计日志',
}
const auditResourceLabels: Record<string, string> = {
  user: '用户', workspace: '工作区', workspace_member: '成员关系', workspace_invitation: '邀请',
  workflow: '工作流', conversation: '会话', model_config: '模型配置', model_catalog: '模型目录',
  knowledge_base: '知识库', knowledge_document: '知识库文档',
  auth_session: '登录会话', audit_log: '审计日志',
}

function formatTime(value?: string) {
  if (!value) return '-'
  try {
    return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).format(new Date(value))
  } catch {
    return value
  }
}

function auditActionLabel(action: string) { return auditActionLabels[action] || action }
function auditResourceLabel(resourceType: string) { return auditResourceLabels[resourceType] || resourceType }
function safeDownloadName(value?: string) { return (value || '当前工作区').replace(/[\\/:*?"<>|]/g, '_').slice(0, 60) }

export default function WorkspaceSettingsPage() {
  const router = useRouter()
  const [workspaces, setWorkspaces] = useState<Workspace[]>([])
  const [workspaceId, setWorkspaceId] = useState('')
  const [members, setMembers] = useState<Member[]>([])
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [capabilities, setCapabilities] = useState<Record<string, boolean>>({})
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([])
  const [auditAction, setAuditAction] = useState('')
  const [auditResourceType, setAuditResourceType] = useState('')
  const [section, setSection] = useState<'members' | 'security'>('members')
  const [workspaceMenuOpen, setWorkspaceMenuOpen] = useState(false)
  const [memberQuery, setMemberQuery] = useState('')
  const [notice, setNotice] = useState('')
  const [token, setToken] = useState('')
  const [invitationUrl, setInvitationUrl] = useState('')
  const [invitationWorkspaceId, setInvitationWorkspaceId] = useState('')
  const [currentUser, setCurrentUser] = useState<CurrentUser | null>(null)
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null)
  const [confirming, setConfirming] = useState(false)
  const current = useMemo(() => workspaces.find(workspace => workspace.id === workspaceId), [workspaces, workspaceId])
  const canManageMembers = Boolean(capabilities['workspace.member.manage'])
  const canTransferOwner = Boolean(capabilities['workspace.owner.transfer'])
  const canRemoveMembers = current?.role === 'owner'
  const canReadAudit = Boolean(capabilities['audit.read'])
  const visibleMembers = useMemo(() => {
    const query = memberQuery.trim().toLocaleLowerCase()
    if (!query) return members
    return members.filter(member => `${member.name} ${member.email}`.toLocaleLowerCase().includes(query))
  }, [memberQuery, members])

  const auditSearch = (limit: number) => {
    const params = new URLSearchParams({ limit: String(limit) })
    if (auditAction) params.set('action', auditAction)
    if (auditResourceType) params.set('resource_type', auditResourceType)
    return params.toString()
  }

  const load = async (id = localStorage.getItem('qianzhi_workspace_id') || '') => {
    const list = await apiGet<Workspace[]>('/auth/workspaces')
    setWorkspaces(list)
    const selected = id || list[0]?.id || ''
    setWorkspaceId(selected)
    if (!selected) return

    const [memberReply, capabilityReply, me] = await Promise.all([
      apiGet<{ members: Member[] }>(`/auth/workspaces/${selected}/members`),
      apiGet<Capabilities>(`/auth/workspaces/${selected}/capabilities`),
      apiGet<CurrentUser>('/auth/me'),
    ])
    setMembers(memberReply.members)
    setCapabilities(capabilityReply.capabilities || {})
    setCurrentUser(me)

    if (capabilityReply.capabilities?.['workspace.member.manage']) {
      const invitationReply = await apiGet<{ invitations: Invitation[] }>(`/auth/workspaces/${selected}/invitations`)
      setInvitations(invitationReply.invitations)
    } else {
      setInvitations([])
    }
    if (section === 'security' && capabilityReply.capabilities?.['audit.read']) {
      const auditReply = await apiGet<{ logs: AuditLog[] }>(`/auth/workspaces/${selected}/audit-logs?${auditSearch(50)}`)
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
    await apiPost(`/auth/switch-workspace?workspace_id=${encodeURIComponent(id)}`)
    localStorage.setItem('qianzhi_workspace_id', id)
    await load(id)
  }

  const invite = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const reply = await apiPost<{ token: string }>(`/auth/workspaces/${workspaceId}/invitations`, {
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

  const resendInvitation = async (invitation: Invitation) => {
    const reply = await apiPost<{ token: string }>(`/auth/workspaces/${workspaceId}/invitations/${invitation.id}/resend`)
    setToken(reply.token)
    setInvitationUrl(`${window.location.origin}/invitations/accept?token=${encodeURIComponent(reply.token)}`)
    setInvitationWorkspaceId(workspaceId)
    setNotice(`已生成 ${invitation.email} 的新邀请链接，旧链接已失效。`)
    await load(workspaceId)
  }

  const transfer = async (member: Member) => {
    setConfirmation({
      title: '移交工作区所有权',
      description: `将所有权移交给 ${member.name} 后，你会降为管理员，且不能直接撤回此操作。`,
      confirmLabel: '确认移交',
      onConfirm: async () => {
        await apiPost(`/auth/workspaces/${workspaceId}/members/${member.membershipId}/transfer-owner`)
        setNotice(`已将所有权转移给 ${member.name}`)
        await load(workspaceId)
      },
    })
  }

  const changeMemberRole = async (member: Member, role: string) => {
    try {
      await apiPatch(`/auth/workspaces/${workspaceId}/members/${member.membershipId}`, { role })
      setNotice(`已将 ${member.name} 的角色更新为${roles[role] || role}。`)
      await load(workspaceId)
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : '角色更新失败，请稍后重试。')
    }
  }

  const leaveWorkspace = async () => {
    setConfirmation({
      title: '退出工作区',
      description: '退出后将无法访问其中的资源，除非管理员再次邀请你加入。',
      confirmLabel: '确认退出',
      onConfirm: async () => {
        await apiDelete(`/auth/workspaces/${workspaceId}/leave`)
        localStorage.removeItem('qianzhi_workspace_id')
        router.replace('/')
      },
    })
  }

  const exportAuditLogs = async () => {
    try {
      const response = await fetch(publicApiUrl(`/auth/workspaces/${workspaceId}/audit-logs/export?${auditSearch(10_000)}`), {
        method: 'POST',
        headers: {
          ...csrfHeaders(),
          ...(localStorage.getItem('qianzhi_workspace_id') ? { 'X-Workspace-ID': localStorage.getItem('qianzhi_workspace_id')! } : {}),
        },
        credentials: 'include',
      })
      if (!response.ok) throw new Error(`导出失败 (${response.status})`)
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `审计日志-${safeDownloadName(current?.name)}-${new Date().toISOString().slice(0, 10)}.csv`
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

  return (
    <main className="workspaceSettingsPage">
      <div className="settingsLayout">
        <button className="backButton" aria-label="返回工作台" onClick={() => router.push('/')}><img src="/workspace-ui/left.png" alt="" /></button>
        <section className="settingsContent">
          <div className="settingsTitle"><span className="settingsTitleIcon"><img src="/workspace-ui/workspace.png" alt="" /></span><h1>工作区设置</h1></div>
          <nav className="settingsTabs" aria-label="工作区设置">
            <button className={section === 'members' ? 'active' : ''} onClick={() => setSection('members')}><img src="/workspace-ui/people.png" alt="" />常规与成员</button>
            <button className={section === 'security' ? 'active' : ''} disabled={!canReadAudit} onClick={() => setSection('security')}><img src="/workspace-ui/security.png" alt="" />安全与权限</button>
          </nav>
          <div className="settingsHeading">
            <div>
              <h1>工作区与成员</h1>
              <span>管理团队成员、角色邀请与安全审计</span>
            </div>
            <div className="workspaceSelect">
              <span>当前选定工作区：</span>
              <button type="button" aria-haspopup="listbox" aria-expanded={workspaceMenuOpen} onClick={() => setWorkspaceMenuOpen(open => !open)}>
                <span>{current ? `${current.name} · ${roles[current.role]}` : '正在加载工作区'}</span><ChevronDown size={13} />
              </button>
              {workspaceMenuOpen && <div className="workspaceOptions" role="listbox">
                {workspaces.map(workspace => <button type="button" role="option" aria-selected={workspace.id === workspaceId} className={workspace.id === workspaceId ? 'selected' : ''} key={workspace.id} onClick={() => { setWorkspaceMenuOpen(false); void switchTo(workspace.id) }}>{workspace.name} · {roles[workspace.role]}</button>)}
              </div>}
            </div>
          </div>

          {notice && <div className="settingsNotice">{notice}</div>}

          <div className="summaryCard">
            <div>
              <h2>{current?.name || '正在加载工作区'}</h2>
              <p>工作区角色：<b>{roles[current?.role || 'member']}</b><i />工作区成员：<strong>{members.length}</strong> 位</p>
            </div>
            {current?.role !== 'owner' && <button className="leaveWorkspaceButton" onClick={() => void leaveWorkspace()}>退出工作区</button>}
          </div>

          {section === 'members' && canManageMembers && (
            <div className="settingsGrid">
              <section className="settingsCard">
                <div className="cardHeading">
                  <span className="cardIcon cardIconBlue"><img src="/workspace-ui/invite.png" alt="" /></span><div><h2>邀请成员</h2><p>邀请仅可使用一次，并在7天后消失</p></div>
                </div>
                <form onSubmit={invite} className="inviteForm">
                  <label>成员账号：<input data-testid="invitation-email" name="email" type="email" required placeholder="name@company.com" /></label>
                  <label>角色：<select data-testid="invitation-role" name="role" defaultValue="member">
                    <option value="viewer">观察者</option>
                    <option value="member">成员</option>
                    <option value="editor">编辑者</option>
                    <option value="admin">管理员</option>
                  </select></label>
                  <button data-testid="create-invitation"><img src="/workspace-ui/create-invite.png" alt="" />创建邀请</button>
                </form>
                {token && invitationWorkspaceId === workspaceId && <div data-testid="invitation-url" className="tokenBox inviteLinkBox"><code>{invitationUrl}</code><button type="button" title="复制接受链接" onClick={() => navigator.clipboard.writeText(invitationUrl)}><Copy size={16} /></button><button type="button" title="打开接受页" onClick={() => window.open(invitationUrl, '_blank', 'noopener,noreferrer')}>打开</button></div>}
              </section>

              <section className="settingsCard">
                <div className="cardHeading">
                  <span className="cardIcon cardIconPurple"><img src="/workspace-ui/inbox.png" alt="" /></span><div><h2>待处理</h2><p>{invitations.filter(invitation => !invitation.acceptedAt && !invitation.revokedAt).length}个待处理</p></div>
                </div>
            <div className="inviteList pendingInviteList">
                  {invitations.filter(invitation => !invitation.acceptedAt && !invitation.revokedAt).length === 0 && <div className="pendingEmpty"><span className="pendingSkeleton"><i /><b /></span><p>暂无处理请求</p></div>}
                  {invitations.filter(invitation => !invitation.acceptedAt && !invitation.revokedAt).map(invitation => (
                    <div data-testid="invitation-row" className="inviteRow" key={invitation.id}>
                      <div className="emailAvatar">{invitation.email[0].toUpperCase()}</div>
                      <div className="inviteIdentity"><b title={invitation.email}>{invitation.email}</b><span>{roles[invitation.role]} · {invitation.acceptedAt ? '已接受' : invitation.revokedAt ? '已撤销' : '等待接受'}</span></div>
                      {!invitation.acceptedAt && !invitation.revokedAt && <div className="inviteActions"><button data-testid="resend-invitation" className="textLink" onClick={() => void resendInvitation(invitation)}>重新生成链接</button><button data-testid="revoke-invitation" className="textDanger" onClick={() => setConfirmation({ title: '撤销邀请', description: `撤销后，${invitation.email} 将无法使用当前邀请链接加入工作区。`, confirmLabel: '确认撤销', onConfirm: async () => { await apiDelete(`/auth/workspaces/${workspaceId}/invitations/${invitation.id}`); await load(workspaceId) } })}>撤销</button></div>}
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}

          {section === 'members' && <section className="settingsCard membersCard">
            <div className="cardHeading">
              <span className="cardIcon cardIconBlue"><img src="/workspace-ui/members.png" alt="" /></span><div><h2>成员管理 <span className="memberPill">{members.length}人</span></h2><p>角色变更立即影响工作区资源权限</p></div>
              <label className="memberSearch"><img src="/workspace-ui/search.png" alt="" /><input value={memberQuery} onChange={event => setMemberQuery(event.target.value)} placeholder="查找成员" aria-label="查找成员" /></label>
            </div>
            <div className="memberTable">
              <div className="memberTableHead"><span>成员</span><span>角色</span><span>操作</span></div>
              {visibleMembers.map(member => (
                <div data-testid="member-row" className="memberRow" key={member.id}>
                  <div className="memberIdentity"><div className="memberAvatar"><i /><b /></div><div><b>{member.name}</b><span>{member.email}</span></div></div>
                  <select
                    data-testid="member-role"
                    value={member.role}
                    disabled={!canManageMembers || member.role === 'owner' || (current?.role === 'admin' && (member.id === currentUser?.id || member.role === 'admin'))}
                    onChange={event => void changeMemberRole(member, event.target.value)}
                  >
                    {member.role === 'owner' && <option value="owner">所有者</option>}
                    <option value="admin">管理员</option>
                    <option value="editor">编辑者</option>
                    <option value="member">成员</option>
                    <option value="viewer">观察者</option>
                  </select>
                  {member.role === 'owner' ? <span className="ownerNote">工作区所有者</span> : (
                    <div className="memberActions">
                      {canTransferOwner && <button data-testid="transfer-owner" className="textLink" onClick={() => transfer(member)}>转移所有权</button>}
                      {canRemoveMembers && <button className="textDanger" onClick={() => setConfirmation({ title: '移除成员', description: `移除 ${member.name} 后，对方将立即失去此工作区的访问权限。`, confirmLabel: '确认移除', onConfirm: async () => { await apiDelete(`/auth/workspaces/${workspaceId}/members/${member.membershipId}`); await load(workspaceId) } })}>移除</button>}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>}

          {section === 'security' && canReadAudit && (
            <section className="settingsCard membersCard auditCard">
              <div className="cardHeading">
                <div><h2>安全审计</h2><p>仅展示当前工作区内的成员、模型、知识库与资源安全事件。</p></div>
                <button type="button" className="textLink auditExportButton" onClick={() => void exportAuditLogs()}><Download size={15} />导出 CSV</button>
              </div>
              <div className="auditFilters" aria-label="审计筛选">
                <label>动作
                  <select data-testid="audit-action-filter" value={auditAction} onChange={event => setAuditAction(event.target.value)}>
                    <option value="">全部动作</option>
                    <option value="workspace.member.removed">成员移除</option>
                    <option value="workspace.owner.transferred">所有权转移</option>
                    <option value="workspace.invitation.revoked">邀请撤销</option>
                    <option value="auth.password_changed">密码修改</option>
                    <option value="model.config.saved">模型配置保存</option>
                    <option value="model.status.changed">模型启用状态更新</option>
                    <option value="knowledge_base.deleted">知识库删除</option>
                    <option value="knowledge_document.deleted">知识库文档删除</option>
                  </select>
                </label>
                <label>资源
                  <select data-testid="audit-resource-filter" value={auditResourceType} onChange={event => setAuditResourceType(event.target.value)}>
                    <option value="">全部资源</option>
                    <option value="workspace_member">成员关系</option>
                    <option value="workspace_invitation">邀请</option>
                    <option value="user">用户</option>
                    <option value="model_config">模型配置</option>
                    <option value="model_catalog">模型目录</option>
                    <option value="knowledge_base">知识库</option>
                    <option value="knowledge_document">知识库文档</option>
                    <option value="conversation">会话</option>
                    <option value="workflow">工作流</option>
                  </select>
                </label>
                {(auditAction || auditResourceType) && <button type="button" className="textLink" onClick={() => { setAuditAction(''); setAuditResourceType('') }}>清除筛选</button>}
              </div>
              <div className="inviteList auditList">
                {auditLogs.length === 0 && <p className="emptyHint">暂无审计事件。</p>}
                {auditLogs.map(log => (
                  <div className="inviteRow" key={log.id}>
                    <div className="emailAvatar">审</div>
                    <div><b>{auditActionLabel(log.action)}</b><span>{auditResourceLabel(log.resource_type)} · {formatTime(log.created_at)}</span></div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </section>
      </div>
      {confirmation && (
        <div className="workspaceModalOverlay" role="presentation" onMouseDown={() => !confirming && setConfirmation(null)}>
          <section className="workspaceConfirmModal" role="dialog" aria-modal="true" aria-labelledby="workspace-confirm-title" onMouseDown={event => event.stopPropagation()}>
            <button className="workspaceModalClose" aria-label="关闭" disabled={confirming} onClick={() => setConfirmation(null)}><X size={18} /></button>
            <div className="workspaceModalIcon"><AlertTriangle size={20} /></div>
            <h2 id="workspace-confirm-title">{confirmation.title}</h2>
            <p>{confirmation.description}</p>
            <div className="workspaceModalActions">
              <button className="workspaceModalCancel" disabled={confirming} onClick={() => setConfirmation(null)}>取消</button>
              <button data-testid="workspace-confirm" className="workspaceModalConfirm" disabled={confirming} onClick={() => void executeConfirmation()}>{confirming ? '处理中…' : confirmation.confirmLabel}</button>
            </div>
          </section>
        </div>
      )}
    </main>
  )
}
