import type { ReactNode } from 'react'
import type { WorkspaceWithRole } from '@/features/workspaces/api/workspaces'
import { workspaceRoles } from '@/features/workspaces/model/workspace-settings'

type WorkspaceSettingsSection = 'members' | 'security'

type Props = {
  canReadAudit: boolean
  children: ReactNode
  current: WorkspaceWithRole | undefined
  memberCount: number
  notice: string
  onBack: () => void
  onLeaveWorkspace: () => void
  onSectionChange: (section: WorkspaceSettingsSection) => void
  onSelectWorkspace: (workspaceId: string) => void
  onToggleWorkspaceMenu: () => void
  section: WorkspaceSettingsSection
  workspaceId: string
  workspaceMenuOpen: boolean
  workspaces: WorkspaceWithRole[]
}

export function WorkspaceSettingsShell({
  canReadAudit,
  children,
  current,
  memberCount,
  notice,
  onBack,
  onLeaveWorkspace,
  onSectionChange,
  onSelectWorkspace,
  onToggleWorkspaceMenu,
  section,
  workspaceId,
  workspaceMenuOpen,
  workspaces,
}: Props) {
  return (
    <div className="settingsLayout">
      <button className="backButton" aria-label="返回工作台" onClick={onBack}><img src="/workspace-ui/left.png" alt="" /></button>
      <section className="settingsContent">
        <div className="settingsTitle"><span className="settingsTitleIcon"><img src="/workspace-ui/workspace.png" alt="" /></span><h1>工作区设置</h1></div>
        <nav className="settingsTabs" aria-label="工作区设置">
          <button className={section === 'members' ? 'active' : ''} onClick={() => onSectionChange('members')}><img src="/workspace-ui/people.png" alt="" />常规与成员</button>
          <button className={section === 'security' ? 'active' : ''} disabled={!canReadAudit} onClick={() => onSectionChange('security')}><img src="/workspace-ui/security.png" alt="" />安全与权限</button>
        </nav>
        <div className="settingsHeading">
          <div>
            <h1>工作区与成员</h1>
            <span>管理团队成员、角色邀请与安全审计</span>
          </div>
          <div className="workspaceSelect">
            <span>当前选定工作区：</span>
            <button type="button" aria-haspopup="listbox" aria-expanded={workspaceMenuOpen} onClick={onToggleWorkspaceMenu}>
              <span>{current ? `${current.name} · ${workspaceRoles[current.role]}` : '正在加载工作区'}</span><img className="workspaceSelectChevron" src="/workspace-ui/right.png" alt="" />
            </button>
            {workspaceMenuOpen && <div className="workspaceOptions" role="listbox">
              {workspaces.map(workspace => <button type="button" role="option" aria-selected={workspace.id === workspaceId} className={workspace.id === workspaceId ? 'selected' : ''} key={workspace.id} onClick={() => onSelectWorkspace(workspace.id)}>{workspace.name} · {workspaceRoles[workspace.role]}</button>)}
            </div>}
          </div>
        </div>

        {notice && <div className="settingsNotice">{notice}</div>}

        <div className="summaryCard">
          <div>
            <h2>{current?.name || '正在加载工作区'}</h2>
            <p>工作区角色：<b>{workspaceRoles[current?.role || 'member']}</b><i />工作区成员：<strong>{memberCount}</strong> 位</p>
          </div>
          {current?.role !== 'owner' && <button className="leaveWorkspaceButton" onClick={onLeaveWorkspace}>退出工作区</button>}
        </div>

        {children}
      </section>
    </div>
  )
}
