import type { FormEvent } from 'react'
import { Copy } from 'lucide-react'
import type { WorkspaceInvitation } from '@/features/workspaces/api/workspaces'
import { workspaceRoles } from '@/features/workspaces/model/workspace-settings'

type Props = {
  invitationUrl: string
  onCopyInvitationUrl: () => void
  onInvite: (event: FormEvent<HTMLFormElement>) => void
  onOpenInvitationUrl: () => void
  onResendInvitation: (invitation: WorkspaceInvitation) => void
  onRevokeInvitation: (invitation: WorkspaceInvitation) => void
  pendingInvitations: WorkspaceInvitation[]
  showInvitationUrl: boolean
}

export function WorkspaceInvitationsSection({
  invitationUrl,
  onCopyInvitationUrl,
  onInvite,
  onOpenInvitationUrl,
  onResendInvitation,
  onRevokeInvitation,
  pendingInvitations,
  showInvitationUrl,
}: Props) {
  return (
    <div className="settingsGrid">
      <section className="settingsCard">
        <div className="cardHeading">
          <span className="cardIcon cardIconBlue"><img src="/workspace-ui/invite.png" alt="" /></span><div><h2>邀请成员</h2><p>邀请仅可使用一次，并在7天后消失</p></div>
        </div>
        <form onSubmit={onInvite} className="inviteForm">
          <label>成员账号：<input data-testid="invitation-email" name="email" type="email" required placeholder="name@company.com" /></label>
          <label>角色：<select data-testid="invitation-role" name="role" defaultValue="member">
            <option value="viewer">观察者</option>
            <option value="member">成员</option>
            <option value="editor">编辑者</option>
            <option value="admin">管理员</option>
          </select></label>
          <button data-testid="create-invitation"><img src="/workspace-ui/create-invite.png" alt="" />创建邀请</button>
        </form>
        {showInvitationUrl && <div data-testid="invitation-url" className="tokenBox inviteLinkBox"><code>{invitationUrl}</code><button type="button" title="复制接受链接" onClick={onCopyInvitationUrl}><Copy size={16} /></button><button type="button" title="打开接受页" onClick={onOpenInvitationUrl}>打开</button></div>}
      </section>

      <section className="settingsCard">
        <div className="cardHeading">
          <span className="cardIcon cardIconPurple"><img src="/workspace-ui/inbox.png" alt="" /></span><div><h2>待处理</h2><p>{pendingInvitations.length}个待处理</p></div>
          <span className="pendingMenu" aria-hidden="true">•••</span>
        </div>
        <div className="inviteList pendingInviteList">
          {pendingInvitations.length === 0 && <div className="pendingEmpty"><span className="pendingSkeleton"><i /><b /></span><p>暂无处理请求</p></div>}
          {pendingInvitations.map(invitation => (
            <div data-testid="invitation-row" className="inviteRow" key={invitation.id}>
              <div className="emailAvatar">{invitation.email[0].toUpperCase()}</div>
              <div className="inviteIdentity"><b title={invitation.email}>{invitation.email}</b><span>{workspaceRoles[invitation.role]} · {invitation.acceptedAt ? '已接受' : invitation.revokedAt ? '已撤销' : '等待接受'}</span></div>
              {!invitation.acceptedAt && !invitation.revokedAt && <div className="inviteActions"><button data-testid="resend-invitation" className="textLink" onClick={() => onResendInvitation(invitation)}>重新生成链接</button><button data-testid="revoke-invitation" className="textDanger" onClick={() => onRevokeInvitation(invitation)}>撤销</button></div>}
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
