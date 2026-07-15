'use client'

import { FormEvent, useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { ArrowLeft, Building2, ChevronDown, Copy, Mail, MoreHorizontal, Plus, ShieldCheck, Users } from 'lucide-react'
import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api'
import './workspace.css'
import './workspace-ratio.css'
import './actions.css'

type Workspace = { id: string; name: string; role: string }
type Member = { id: string; name: string; email: string; role: string }
type Invitation = { id: string; email: string; role: string; expiresAt: string; acceptedAt?: string; revokedAt?: string }

const roles: Record<string, string> = { owner: '所有者', admin: '管理员', editor: '编辑者', member: '成员' }

export default function WorkspaceSettingsPage() {
  const router = useRouter()
  const [workspaces, setWorkspaces] = useState<Workspace[]>([])
  const [workspaceId, setWorkspaceId] = useState('')
  const [members, setMembers] = useState<Member[]>([])
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [notice, setNotice] = useState('')
  const [token, setToken] = useState('')
  const current = workspaces.find(workspace => workspace.id === workspaceId)

  const load = async (id = localStorage.getItem('qianzhi_workspace_id') || '') => {
    const list = await apiGet<Workspace[]>('/auth/workspaces')
    setWorkspaces(list)
    const selected = id || list[0]?.id || ''
    setWorkspaceId(selected)
    if (selected) {
      const [memberReply, invitationReply] = await Promise.all([
        apiGet<{ members: Member[] }>(`/auth/workspaces/${selected}/members`),
        apiGet<{ invitations: Invitation[] }>(`/auth/workspaces/${selected}/invitations`),
      ])
      setMembers(memberReply.members)
      setInvitations(invitationReply.invitations)
    }
  }

  useEffect(() => {
    load().catch(() => setNotice('工作区信息加载失败，请稍后重试。'))
  }, [])

  const switchTo = async (id: string) => {
    await apiPost(`/auth/switch-workspace?workspace_id=${encodeURIComponent(id)}`)
    localStorage.setItem('qianzhi_workspace_id', id)
    await load(id)
  }

  const invite = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const reply = await apiPost<{ token: string }>(`/auth/workspaces/${workspaceId}/invitations`, { email: form.get('email'), role: form.get('role') })
    setToken(reply.token)
    setNotice('邀请已创建，系统会尝试发送邮件；也可复制令牌安全发送。')
    event.currentTarget.reset()
    load(workspaceId)
  }

  const transfer = async (member: Member) => {
    if (!confirm(`确认将所有权转移给 ${member.name}？你将降为管理员。`)) return
    await apiPost(`/auth/workspaces/${workspaceId}/members/${member.id}/transfer-owner`)
    setNotice(`已将所有权转移给 ${member.name}`)
    load(workspaceId)
  }

  return <main className="workspaceSettingsPage"><header className="settingsTopbar"><button className="backButton" onClick={() => router.push('/')}><ArrowLeft size={17}/>返回工作台</button><div className="settingsBrand"><img src="/brand/qianzhi-qiyuan-mark.png" alt="千智启源"/>千智启源</div></header><div className="settingsLayout"><aside className="settingsSidebar"><p>工作区设置</p><button className="active"><Building2 size={17}/>常规与成员</button><button disabled><ShieldCheck size={17}/>安全与权限</button></aside><section className="settingsContent"><div className="settingsHeading"><div><p className="sectionKicker">WORKSPACE SETTINGS</p><h1>工作区与成员</h1><span>管理团队成员、角色与邀请。</span></div><label className="workspaceSelect"><span>当前工作区</span><select value={workspaceId} onChange={event => switchTo(event.target.value)}>{workspaces.map(workspace => <option key={workspace.id} value={workspace.id}>{workspace.name} · {roles[workspace.role]}</option>)}</select><ChevronDown size={15}/></label></div>{notice && <div className="settingsNotice">{notice}</div>}<div className="summaryCard"><div className="summaryIcon"><Building2 size={21}/></div><div><h2>{current?.name || '正在加载工作区'}</h2><p>你在此工作区的角色：<b>{roles[current?.role || 'member']}</b></p></div><div className="memberCount"><Users size={18}/><b>{members.length}</b><span>位成员</span></div></div><div className="settingsGrid"><section className="settingsCard"><div className="cardHeading"><div><h2>邀请成员</h2><p>邀请仅可使用一次，并在 7 天后失效。</p></div><Mail size={20}/></div><form onSubmit={invite} className="inviteForm"><input name="email" type="email" required placeholder="name@company.com"/><select name="role" defaultValue="member"><option value="member">成员</option><option value="editor">编辑者</option><option value="admin">管理员</option></select><button><Plus size={16}/>创建邀请</button></form>{token && <div className="tokenBox"><code>{token}</code><button type="button" onClick={() => navigator.clipboard.writeText(token)}><Copy size={16}/></button></div>}</section><section className="settingsCard"><div className="cardHeading"><div><h2>待处理邀请</h2><p>{invitations.filter(invitation => !invitation.acceptedAt && !invitation.revokedAt).length} 个待接受</p></div><MoreHorizontal size={20}/></div><div className="inviteList">{invitations.map(invitation => <div className="inviteRow" key={invitation.id}><div className="emailAvatar">{invitation.email[0].toUpperCase()}</div><div><b>{invitation.email}</b><span>{roles[invitation.role]} · {invitation.acceptedAt ? '已接受' : invitation.revokedAt ? '已撤销' : '等待接受'}</span></div>{!invitation.acceptedAt && !invitation.revokedAt && <button className="textDanger" onClick={async () => { await apiDelete(`/auth/workspaces/${workspaceId}/invitations/${invitation.id}`); load(workspaceId) }}>撤销</button>}</div>)}</div></section></div><section className="settingsCard membersCard"><div className="cardHeading"><div><h2>成员</h2><p>角色变更立即影响工作区资源权限。</p></div><span className="memberPill">{members.length} 位成员</span></div><div className="memberTable"><div className="memberTableHead"><span>成员</span><span>角色</span><span>操作</span></div>{members.map(member => <div className="memberRow" key={member.id}><div className="memberIdentity"><div className="emailAvatar">{member.name[0].toUpperCase()}</div><div><b>{member.name}</b><span>{member.email}</span></div></div><select value={member.role} disabled={member.role === 'owner'} onChange={async event => { await apiPatch(`/auth/workspaces/${workspaceId}/members/${member.id}`, { role: event.target.value }); load(workspaceId) }}><option value="owner">所有者</option><option value="admin">管理员</option><option value="editor">编辑者</option><option value="member">成员</option></select>{member.role === 'owner' ? <span className="ownerNote">工作区所有者</span> : <div className="memberActions">{current?.role === 'owner' && <button className="textLink" onClick={() => transfer(member)}>转移所有权</button>}<button className="textDanger" onClick={async () => { await apiDelete(`/auth/workspaces/${workspaceId}/members/${member.id}`); load(workspaceId) }}>移除</button></div>}</div>)}</div></section></section></div></main>
}
