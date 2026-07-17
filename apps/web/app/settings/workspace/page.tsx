'use client'

import { FormEvent, useEffect, useMemo, useState } from 'react'
import { useRouter } from 'next/navigation'
import { ArrowLeft, Building2, ChevronDown, Copy, Mail, MoreHorizontal, Plus, ShieldCheck, Users } from 'lucide-react'
import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api'
import './workspace.css'
import './workspace-ratio.css'
import './actions.css'

type Workspace = { id: string; name: string; role: string }
type Member = { id: string; name: string; email: string; role: string }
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

const roles: Record<string, string> = { owner: '所有者', admin: '管理员', editor: '编辑者', member: '成员', viewer: '观察者' }

function formatTime(value?: string) {
  if (!value) return '-'
  try {
    return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).format(new Date(value))
  } catch {
    return value
  }
}

export default function WorkspaceSettingsPage() {
  const router = useRouter()
  const [workspaces, setWorkspaces] = useState<Workspace[]>([])
  const [workspaceId, setWorkspaceId] = useState('')
  const [members, setMembers] = useState<Member[]>([])
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [capabilities, setCapabilities] = useState<Record<string, boolean>>({})
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([])
  const [section, setSection] = useState<'members' | 'security'>('members')
  const [notice, setNotice] = useState('')
  const [token, setToken] = useState('')
  const current = useMemo(() => workspaces.find(workspace => workspace.id === workspaceId), [workspaces, workspaceId])
  const canManageMembers = Boolean(capabilities['workspace.member.manage'])
  const canTransferOwner = Boolean(capabilities['workspace.owner.transfer'])
  const canReadAudit = Boolean(capabilities['audit.read'])

  const load = async (id = localStorage.getItem('qianzhi_workspace_id') || '') => {
    const list = await apiGet<Workspace[]>('/auth/workspaces')
    setWorkspaces(list)
    const selected = id || list[0]?.id || ''
    setWorkspaceId(selected)
    if (!selected) return

    const [memberReply, capabilityReply] = await Promise.all([
      apiGet<{ members: Member[] }>(`/auth/workspaces/${selected}/members`),
      apiGet<Capabilities>(`/auth/workspaces/${selected}/capabilities`),
    ])
    setMembers(memberReply.members)
    setCapabilities(capabilityReply.capabilities || {})

    if (capabilityReply.capabilities?.['workspace.member.manage']) {
      const invitationReply = await apiGet<{ invitations: Invitation[] }>(`/auth/workspaces/${selected}/invitations`)
      setInvitations(invitationReply.invitations)
    } else {
      setInvitations([])
    }
    if (section === 'security' && capabilityReply.capabilities?.['audit.read']) {
      const auditReply = await apiGet<{ logs: AuditLog[] }>(`/auth/workspaces/${selected}/audit-logs?limit=8`)
      setAuditLogs(auditReply.logs)
    } else {
      setAuditLogs([])
    }
  }

  useEffect(() => {
    load().catch(() => setNotice('工作区信息加载失败，请稍后重试。'))
  }, [section])

  const switchTo = async (id: string) => {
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
    setNotice('邀请已创建，系统会尝试发送邮件；也可复制令牌安全发送。')
    formElement.reset()
    await load(workspaceId)
  }

  const transfer = async (member: Member) => {
    if (!confirm(`确认将所有权转移给 ${member.name}？你将降为管理员。`)) return
    await apiPost(`/auth/workspaces/${workspaceId}/members/${member.id}/transfer-owner`)
    setNotice(`已将所有权转移给 ${member.name}`)
    await load(workspaceId)
  }

  return (
    <main className="workspaceSettingsPage">
      <header className="settingsTopbar">
        <button className="backButton" onClick={() => router.push('/')}><ArrowLeft size={17} />返回工作台</button>
        <div className="settingsBrand"><img src="/brand/qianzhi-qiyuan-mark.png" alt="千智启源" />千智启源</div>
      </header>
      <div className="settingsLayout">
        <aside className="settingsSidebar">
          <p>工作区设置</p>
          <button className={section === 'members' ? 'active' : ''} onClick={() => setSection('members')}><Building2 size={17} />常规与成员</button>
          <button className={section === 'security' ? 'active' : ''} disabled={!canReadAudit} onClick={() => setSection('security')}><ShieldCheck size={17} />安全与权限</button>
        </aside>

        <section className="settingsContent">
          <div className="settingsHeading">
            <div>
              <p className="sectionKicker">WORKSPACE SETTINGS</p>
              <h1>工作区与成员</h1>
              <span>管理团队成员、角色、邀请与安全审计。</span>
            </div>
            <label className="workspaceSelect">
              <span>当前工作区</span>
              <select value={workspaceId} onChange={event => switchTo(event.target.value)}>
                {workspaces.map(workspace => <option key={workspace.id} value={workspace.id}>{workspace.name} · {roles[workspace.role]}</option>)}
              </select>
              <ChevronDown size={15} />
            </label>
          </div>

          {notice && <div className="settingsNotice">{notice}</div>}

          <div className="summaryCard">
            <div className="summaryIcon"><Building2 size={21} /></div>
            <div>
              <h2>{current?.name || '正在加载工作区'}</h2>
              <p>你在此工作区的角色：<b>{roles[current?.role || 'member']}</b></p>
            </div>
            <div className="memberCount"><Users size={18} /><b>{members.length}</b><span>位成员</span></div>
          </div>

          {section === 'members' && canManageMembers && (
            <div className="settingsGrid">
              <section className="settingsCard">
                <div className="cardHeading">
                  <div><h2>邀请成员</h2><p>邀请仅可使用一次，并在 7 天后失效。</p></div>
                  <Mail size={20} />
                </div>
                <form onSubmit={invite} className="inviteForm">
                  <input name="email" type="email" required placeholder="name@company.com" />
                  <select name="role" defaultValue="member">
                    <option value="viewer">观察者</option>
                    <option value="member">成员</option>
                    <option value="editor">编辑者</option>
                    <option value="admin">管理员</option>
                  </select>
                  <button><Plus size={16} />创建邀请</button>
                </form>
                {token && <div className="tokenBox"><code>{token}</code><button type="button" onClick={() => navigator.clipboard.writeText(token)}><Copy size={16} /></button></div>}
              </section>

              <section className="settingsCard">
                <div className="cardHeading">
                  <div><h2>待处理邀请</h2><p>{invitations.filter(invitation => !invitation.acceptedAt && !invitation.revokedAt).length} 个待接受</p></div>
                  <MoreHorizontal size={20} />
                </div>
                <div className="inviteList">
                  {invitations.length === 0 && <p className="emptyHint">暂无邀请。</p>}
                  {invitations.map(invitation => (
                    <div className="inviteRow" key={invitation.id}>
                      <div className="emailAvatar">{invitation.email[0].toUpperCase()}</div>
                      <div><b>{invitation.email}</b><span>{roles[invitation.role]} · {invitation.acceptedAt ? '已接受' : invitation.revokedAt ? '已撤销' : '等待接受'}</span></div>
                      {!invitation.acceptedAt && !invitation.revokedAt && <button className="textDanger" onClick={async () => { await apiDelete(`/auth/workspaces/${workspaceId}/invitations/${invitation.id}`); load(workspaceId) }}>撤销</button>}
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}

          {section === 'members' && <section className="settingsCard membersCard">
            <div className="cardHeading">
              <div><h2>成员</h2><p>角色变更立即影响工作区资源权限。</p></div>
              <span className="memberPill">{members.length} 位成员</span>
            </div>
            <div className="memberTable">
              <div className="memberTableHead"><span>成员</span><span>角色</span><span>操作</span></div>
              {members.map(member => (
                <div className="memberRow" key={member.id}>
                  <div className="memberIdentity"><div className="emailAvatar">{member.name[0].toUpperCase()}</div><div><b>{member.name}</b><span>{member.email}</span></div></div>
                  <select
                    value={member.role}
                    disabled={!canManageMembers || member.role === 'owner'}
                    onChange={async event => { await apiPatch(`/auth/workspaces/${workspaceId}/members/${member.id}`, { role: event.target.value }); load(workspaceId) }}
                  >
                    <option value="owner">所有者</option>
                    <option value="admin">管理员</option>
                    <option value="editor">编辑者</option>
                    <option value="member">成员</option>
                    <option value="viewer">观察者</option>
                  </select>
                  {member.role === 'owner' ? <span className="ownerNote">工作区所有者</span> : (
                    <div className="memberActions">
                      {canTransferOwner && <button className="textLink" onClick={() => transfer(member)}>转移所有权</button>}
                      {canManageMembers && <button className="textDanger" onClick={async () => { await apiDelete(`/auth/workspaces/${workspaceId}/members/${member.id}`); load(workspaceId) }}>移除</button>}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>}

          {section === 'security' && canReadAudit && (
            <section className="settingsCard membersCard auditCard">
              <div className="cardHeading">
                <div><h2>安全审计</h2><p>仅展示当前工作区的成员、邀请、会话和工作区安全事件。</p></div>
                <ShieldCheck size={20} />
              </div>
              <div className="inviteList auditList">
                {auditLogs.length === 0 && <p className="emptyHint">暂无审计事件。</p>}
                {auditLogs.map(log => (
                  <div className="inviteRow" key={log.id}>
                    <div className="emailAvatar">审</div>
                    <div><b>{log.action}</b><span>{log.resource_type} · {formatTime(log.created_at)}</span></div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </section>
      </div>
    </main>
  )
}
