import type { WorkspaceMember } from '@/features/workspaces/api/workspaces'
import { isWorkspaceMemberRoleDisabled, workspaceMemberAvatarLabel } from '@/features/workspaces/model/workspace-settings'

type Props = {
  canManageMembers: boolean
  canRemoveMembers: boolean
  canTransferOwner: boolean
  currentUserId?: string
  currentWorkspaceRole?: string
  memberCount: number
  memberQuery: string
  members: WorkspaceMember[]
  onMemberQueryChange: (query: string) => void
  onRemoveMember: (member: WorkspaceMember) => void
  onRoleChange: (member: WorkspaceMember, role: string) => void
  onTransferOwner: (member: WorkspaceMember) => void
}

export function WorkspaceMembersSection({
  canManageMembers,
  canRemoveMembers,
  canTransferOwner,
  currentUserId,
  currentWorkspaceRole,
  memberCount,
  memberQuery,
  members,
  onMemberQueryChange,
  onRemoveMember,
  onRoleChange,
  onTransferOwner,
}: Props) {
  return (
    <section className="settingsCard membersCard">
      <div className="cardHeading">
        <span className="cardIcon cardIconBlue"><img src="/workspace-ui/members.png" alt="" /></span><div><h2>成员管理 <span className="memberPill">{memberCount}人</span></h2><p>角色变更立即影响工作区资源权限</p></div>
        <label className="memberSearch"><img src="/workspace-ui/search.png" alt="" /><input value={memberQuery} onChange={event => onMemberQueryChange(event.target.value)} placeholder="查找成员" aria-label="查找成员" /></label>
      </div>
      <div className="memberTable">
        <div className="memberTableHead"><span>成员</span><span>角色</span><span>操作</span></div>
        {members.map(member => (
          <div data-testid="member-row" className="memberRow" key={member.id}>
            <div className="memberIdentity"><div className="memberAvatar" aria-hidden="true">{workspaceMemberAvatarLabel(member.name, member.email)}</div><div><b>{member.name}</b><span>{member.email}</span></div></div>
            <select
              data-testid="member-role"
              value={member.role}
              disabled={isWorkspaceMemberRoleDisabled({ canManageMembers, currentUserId, currentWorkspaceRole, member })}
              onChange={event => onRoleChange(member, event.target.value)}
            >
              {member.role === 'owner' && <option value="owner">所有者</option>}
              <option value="admin">管理员</option>
              <option value="editor">编辑者</option>
              <option value="member">成员</option>
              <option value="viewer">观察者</option>
            </select>
            {member.role === 'owner' ? <span className="ownerNote">工作区所有者</span> : (
              <div className="memberActions">
                {canTransferOwner && <button data-testid="transfer-owner" className="textLink" onClick={() => onTransferOwner(member)}>转移所有权</button>}
                {canRemoveMembers && <button className="textDanger" onClick={() => onRemoveMember(member)}>移除</button>}
              </div>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}
