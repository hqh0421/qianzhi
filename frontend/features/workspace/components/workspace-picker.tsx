import Link from 'next/link'

export function WorkspacePicker({ isSidebarCollapsed, onToggleSidebar }: { isSidebarCollapsed: boolean; onToggleSidebar: () => void }) {
  return (
    <div className="workspacePicker">
      <Link className="workspaceIdentity" href="/settings/workspace" title="切换工作区">
        <img className="workspaceBrandMini" src="/brand/qianzhi-qiyuan-mark.png" alt="" />
        <span>智能工作台</span>
        <img className="homeWorkspaceCaret" src="/home-ui/dropdown.png" alt="" />
      </Link>
      <button className="sidebarCollapseButton" onClick={onToggleSidebar} title={isSidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'} type="button">
        <img
          className="homeSidebarCollapse"
          src={isSidebarCollapsed ? '/home-ui/sidebar-expand-new.png' : '/home-ui/sidebar-collapse-new.png'}
          alt=""
        />
      </button>
    </div>
  )
}
